"""Agent loop: the harness execution core.

Two interfaces:
  1) TUI: for ev in agent.run(text): ... (confirmation callback)
  2) Web: agent.step(approve=True|False) (resumable UI actions)

StepResult.status values:
  FINAL: response complete, task finished.
  CONTINUE: tools executed; call step() again.
  NEEDS_CONFIRMATION: pending_calls await approval.
  ABORTED: stopped by the user or an explicit test limit.
  ERROR: API or parsing failure."""
from __future__ import annotations

from .i18n import input_pattern, t

import enum
import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Generator

from harness.config import Config
from harness.changes import ChangeJournal
from harness.llm import LLMClient, parse_tool_arguments
from harness.next_step import NextStepStreamFilter, derive_next_step, split_next_step
from harness.processes import ProcessManager
from harness.repo_index import RepoIndex
from harness.research import (GenerationStopped, ResearchLedger,
                              synthesize_research)
from harness.prompts import NEXT_STEP_CLOSING, next_step_enabled, system_prompt
from harness.safety import Risk, SafetyPolicy
from harness.session import Session
from harness.task_plan import TaskPlanStore
from harness.tools.base import AgentContext, ToolRegistry
from harness.work_modes import WORK_MODES, normalize_work_mode


class Status(str, enum.Enum):
    FINAL = "final"
    CONTINUE = "continue"
    NEEDS_CONFIRMATION = "needs_confirmation"
    ABORTED = "aborted"
    ERROR = "error"


@dataclass
class StepResult:
    status: Status
    text: str = ""
    pending_calls: list = field(default_factory=list)   # Tool calls awaiting approval.
    pending_summary: list[str] = field(default_factory=list)  # Human-readable action descriptions.
    tool_trace: list = field(default_factory=list)       # [(name, args, result), ...] from this step
    reasoning: str = ""


EventCb = Callable[[str, object], None]  # text/reasoning/tool_delta/tool_start/tool_result

# Communication protocol enforced by the harness.
TASK_PROTOCOL_NOTE = (
    "[TASK PROTOCOL - follow for this task] "
    "(1) START: before any tool call, briefly confirm (1-2 sentences, user's language) "
    "what the task is and your plan. "
    "When the task has multiple implementation or verification steps, use task_plan(action='set', ...) before "
    "the first write and task_plan(action='update_step', ...) as meaningful steps finish. "
    "(2) PROGRESS: during longer work include one-sentence status updates "
    "(what you found/did, what you do next). "
    "Before finishing substantial work, use proportionate verification when it helps: re-check "
    "the request, inspect results, and run relevant checks. This is guidance, not a reason to "
    "override the user's requested scope, structure, or implementation form. "
    "(3) FINISH: when the task is done, ALWAYS end with a structured summary with these sections "
    "(use the user's language; skip sections that do not apply): "
    "✅ Done/Changed - exact files (paths) and what changed; "
    "🔍 Found - relevant findings (read-only, nothing changed); "
    "📋 Next steps - concrete suggested follow-up; "
    "⏸️ Postponed - what was deliberately left out and why. "
    "After the summary, list every file you changed under the exact heading "
    "'CHANGES:' (keep this heading in English even when writing another "
    "language), one per line as "
    "'- <path> | <one plain sentence in the user's language about what you changed there>'."
)
WRITING_PROTOCOL_NOTE = (
    "[WRITING PROTOCOL - follow for this task] "
    "Before editing, briefly confirm the writing goal, intended audience, tone, and constraints. "
    "Preserve all requested meaning and continuity. During longer work give short progress updates. "
    "Finish with a clear human summary: what was written or revised, important choices, and any "
    "open questions. Do not introduce coding, Git, build, or test terminology unless relevant."
)
# Opt-in per conversation (the "Plan first" switch). The owner asked for
# planning as a mode someone chooses, never as a gate on every request.
PLAN_FIRST_NOTE = (
    "[PLAN FIRST MODE] The owner wants a plan before implementation in this chat. "
    "If this message starts a new task: before any file change, lay out a short "
    "plan (use task_plan(action='set', ...) where available so it shows in the interface), then "
    "end your turn asking for approval - do not implement yet. "
    "If the owner is approving or adjusting a plan you just proposed (for example "
    "'yes', 'go ahead', or 'skip step 3'): do not re-plan - carry the approved "
    "plan into task_plan(action='set', ...), apply the adjustments, and implement it."
)
PROGRESS_NOTE = (
    "[PROGRESS UPDATE REQUIRED] Before or together with your next tool call, give the user "
    "a ONE-sentence status update in their language: what you found/did so far and what you "
    "are doing next."
)
SUMMARY_NOTE = (
    "[FINAL SUMMARY REQUIRED] The task ended without the required structured summary. "
    "Write it now, in the user's language, short and concrete: "
    "✅ Done/Changed (exact files + what changed) · 🔍 Found (read-only findings) · "
    "📋 Next steps (concrete) · ⏸️ Postponed (why). "
    "Then list changed files under the exact heading 'CHANGES:' as "
    "'- <path> | <one plain sentence>'."
)
WRITING_SUMMARY_NOTE = (
    "[WRITING SUMMARY REQUIRED] Briefly summarize what was written or revised, the important "
    "creative/editorial choices, and any open questions. Use the user's language."
)
_PROTOCOL_MARKS = ("[TASK PROTOCOL", "[WRITING PROTOCOL", "[PROGRESS UPDATE",
                   "[FINAL SUMMARY", "[WRITING SUMMARY")
TOOL_STEPS_BEFORE_UPDATE = 4   # Request an update after this many tool steps without user-facing text.
# A cycle of two to four different tool steps seen this many times in a row earns
# the same advisory loop warning as one step repeated (owner, 2026-10-07: an agent
# cycled through three plan checks 190 times and the exact-repeat check never fired).
LOOP_CYCLE_REPEATS = 3


def repeated_cycle(history: list[str]) -> int:
    """The length of a cycle of two to four different steps that ends `history` LOOP_CYCLE_REPEATS times, else 0."""
    for size in (2, 3, 4):
        span = size * LOOP_CYCLE_REPEATS
        tail = history[-span:]
        cycle = tail[:size]
        if len(tail) == span and len(set(cycle)) > 1 and all(step == cycle[i % size] for i, step in enumerate(tail)):
            return size
    return 0
MIN_TOOLS_FOR_SUMMARY = 3      # Tasks that change files with at least this many tools require a structured summary.
COMPRESS_AT = 0.85             # Compress automatically at 85 percent of the context limit.
KEEP_FRACTION = 0.25           # Share of the limit kept as live recent work after a
                               # compression; observation masking handles bulky tool logs first
                               # so full summarization happens less often and preserves more memory.
IMAGES_KEPT = 4                # Screenshots still sent once context pressure forces pruning.
TOOL_OUTPUTS_KEPT = 8          # Recent tool outputs kept verbatim when masking older bulky logs.
PRUNE_WORTH = 0.05             # Pruning must free this share of the context to earn its rewrite.
OVERFLOW_RE = re.compile(
    r"exceeds.{0,40}context|context.{0,40}(exceed|full|too (large|long))|"
    r"prompt is too long|maximum context|leaves no room to answer",
    re.IGNORECASE,
)
# Some inference servers parse tool calls strictly and fail the whole reply when
# one is not in the format the chat template defines, instead of returning it as text.
MALFORMED_TOOL_CALL_RE = re.compile(r"malformed tool call", re.IGNORECASE)
# Consecutive unreadable replies before the step reports the error; any readable
# reply starts the count again.
MALFORMED_TOOL_CALL_RETRIES = 3
MALFORMED_TOOL_CALL_NOTE = (
    "[TOOL CALL NOT READ] The server could not parse the tool call in your last reply ({detail}), "
    "so the reply was discarded and no tool ran. Make the call again, exactly in the tool-call "
    "format the system prompt defines, one complete call per block."
)
THINKING_LOOP_NOTE = (
    "[THINKING LOOP INTERRUPTED] Your previous internal reasoning repeated itself verbatim and was "
    "stopped to save time. Take a concise next tool action or provide a direct final answer."
)
OVERTHINKING_NOTE = (
    "[THINKING LIMIT REACHED] Your previous internal reasoning spent too long circling without "
    "committing to an answer and was stopped. Give a direct, concise answer or call the next tool now."
)
_LOCAL_DOCUMENT_PATTERN = input_pattern("document_operation_pattern")
DOCUMENT_OPERATION_RE = re.compile(
    r"(?:save|export|create).{0,80}(?:pdf|docx|markdown|file)|"
    r"(?:pdf|docx|markdown).{0,80}(?:save|export|create)"
    + ("|" + _LOCAL_DOCUMENT_PATTERN if _LOCAL_DOCUMENT_PATTERN else ""),
    re.IGNORECASE,
)
COMPLETION_REVIEW_NOTE = (
    "[COMPLETION READINESS REVIEW - guidance, not a hard gate] The task changed project files, "
    "but the operational record still shows: {issues}. Before finishing, decide what is "
    "proportionate: complete/update the task plan, run a relevant check, inspect the diff (git_diff, "
    "or list_task_changes outside a Git repository), or "
    "briefly explain why an item is not useful for this task. Preserve the user's requested "
    "scope and implementation form."
)
SKILL_DISTILLATION_NOTE = (
    "[SKILL HINT] You have completed several steps on this workflow. If the procedure is reusable "
    "across future tasks (or if an active skill needed a fix), you may save or refine it in user "
    "or project scope with manage_skill; skip if this work is purely one-off."
)
MIN_TOOLS_FOR_SKILL_HINT = 6
MIN_STEPS_FOR_SKILL_HINT = 4


def _looks_structured(text: str) -> bool:
    if len(text) > 800:
        return True
    return any(m in text for m in ("✅", "🔍", "📋", "⏸", "##", "- **", "\n- "))


class Agent:
    def __init__(self, cfg: Config, llm: LLMClient, session: Session, registry: ToolRegistry,
                 safety: SafetyPolicy, mode: str = "agent", on_event: EventCb | None = None,
                 abort_flag: threading.Event | None = None,
                 process_manager: ProcessManager | None = None,
                 browser_manager: Any | None = None,
                 work_mode: str | None = None,
                 may_abort_prefill: Callable[[], bool] | None = None):
        self.cfg = cfg
        self.llm = llm
        self.session = session
        # The conversation outlives model switches; its picture estimate follows the model of this run.
        try:
            session.image_token_cost = int(cfg.model().get("image_tokens") or Session.IMAGE_TOKENS)
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
        self.registry = registry
        self.safety = safety
        self.work_mode = normalize_work_mode(work_mode, mode)
        self.mode = WORK_MODES[self.work_mode].agent_mode
        self.on_event = on_event
        if isinstance(llm, LLMClient):
            # Also cover planning, synthesis and compression calls sharing this client.
            llm.on_prompt_progress = lambda progress: self.emit("prompt_progress", progress)
            llm.on_generation_started = lambda: self.emit("generation_started", None)
        self.abort_flag = abort_flag or threading.Event()
        # Whether an interruption may cut the prompt read short. See llm.stream.
        self.may_abort_prefill = may_abort_prefill
        configured_workspace = cfg.agent.get("workspace")
        candidate_workspace = (Path(configured_workspace).resolve()
                               if configured_workspace else None)
        project_workspace = (candidate_workspace
                             if candidate_workspace and candidate_workspace.is_dir() else None)
        self.ctx = AgentContext(
            cfg=cfg, session=session,
            workspace=project_workspace or Path.cwd().resolve(),
            project_workspace=project_workspace,
            work_mode=self.work_mode,
            registry=registry,
            abort_flag=self.abort_flag,
        )
        self.ctx.changes = ChangeJournal(session, self.ctx.workspace)
        self.ctx.processes = process_manager or ProcessManager()
        self.ctx.processes.bind_session(session)
        if browser_manager is None:
            from harness.browser import BrowserSession
            browser_manager = BrowserSession(session)
        browser_manager.bind_session(session)
        self.ctx.browser = browser_manager
        self.ctx.repo_index = RepoIndex(project_workspace) if project_workspace else None
        if project_workspace:
            from harness.code_index import CodeIndex
            self.ctx.code_index = CodeIndex(project_workspace)
        self.ctx.research = ResearchLedger(session)
        self.ctx.task_plan = TaskPlanStore(session)
        restored_paths = self.ctx.task_plan.load().get("active_paths") or []
        self._active_context_paths: list[Path] = [Path(path) for path in restored_paths]
        self._steps = 0
        self._pending: list[dict] = []          # Tool calls awaiting confirmation.
        self._pending_text = ""
        self._tools_used_this_task = 0
        self._tool_steps_since_update = 0
        self._summary_requested = False
        self._tool_call_history: list[str] = []
        self._cycle_warned_at = -1
        self._reasoning_loop_retried = False
        self._repo_snapshot_cache: str | None = None
        self._recalled_memory_block: str = ""
        self._recalled_memory_meta: dict = {}
        self._skill_nudge_sent = False
        self._skill_managed_this_task = False
        self._next_step_hint = ""             # The model's latest guess in this task.
        restored = self.session.load_task_state()
        if restored.get("status") in ("running", "waiting_confirmation"):
            self._steps = int(restored.get("steps", 0))
            self._pending = list(restored.get("pending_calls") or [])
            self._pending_text = str(restored.get("pending_text") or "")

    # ------------------------------------------------------------------
    def emit(self, kind: str, payload) -> None:
        if self.on_event:
            try:
                self.on_event(kind, payload)
            except Exception:
                pass

    def set_mode(self, mode: str) -> None:
        if mode not in ("chat", "agent", "computer"):
            raise ValueError(f"Unknown mode: {mode}")
        self.mode = mode
        self.work_mode = normalize_work_mode(None, mode)
        self.ctx.work_mode = self.work_mode

    def set_work_mode(self, work_mode: str) -> None:
        self.work_mode = normalize_work_mode(work_mode, self.mode)
        self.mode = WORK_MODES[self.work_mode].agent_mode
        self.ctx.work_mode = self.work_mode

    def set_workspace(self, path: str | Path) -> Path:
        """Set the tools' working directory.

        For a file path, use its parent directory. Return the absolute path; raise ValueError if it does not exist."""
        p = Path(str(path).strip().strip('"').strip("'")).expanduser()
        p = p.resolve()
        if p.is_file():
            p = p.parent
        if not p.is_dir():
            raise ValueError(f"Directory does not exist: {p}")
        self.ctx.workspace = p
        self.ctx.project_workspace = p
        self.ctx.changes.set_workspace(p)
        if self.ctx.repo_index is None:
            self.ctx.repo_index = RepoIndex(p)
        else:
            self.ctx.repo_index.set_workspace(p)
        if self.ctx.code_index is None:
            from harness.code_index import CodeIndex
            self.ctx.code_index = CodeIndex(p)
        else:
            self.ctx.code_index.set_workspace(p)
        self._repo_snapshot_cache = None
        return p

    @property
    def workspace(self) -> Path:
        return self.ctx.workspace

    @property
    def tools_enabled(self) -> bool:
        return WORK_MODES[self.work_mode].task_protocol

    # ------------------------------------------------------------------
    def refresh_system_prompt(self) -> None:
        """Rebuild the system prompt for the current work mode and workspace.

        The result is deliberately stable: memory and skills moved to the dynamic
        context block, so a task start no longer changes the first tokens of the
        request and the server keeps its processed prompt."""
        from harness.prompts import build_system_prompt
        if self.session.messages and self.session.messages[0]["role"] == "system":
            prompt = build_system_prompt(
                self.mode, self.cfg, self.ctx.project_workspace, self.work_mode)
            self.session.messages[0]["content"] = prompt

    def _refresh_recalled_memory(self, query: str) -> None:
        """Compute associative memory recall once per user turn (read-only during tool steps)."""
        try:
            from harness import cognitive_memory
            from harness.memory import MemoryStore
            active_bullets = MemoryStore(self.cfg, self.ctx.project_workspace, self.work_mode).active_bullet_texts()
            result = cognitive_memory.recall_for_turn(
                self.cfg,
                query,
                work_mode=self.work_mode,
                workspace=self.ctx.project_workspace,
                exclude_texts=active_bullets,
            )
            self._recalled_memory_block = cognitive_memory.CognitiveBrain.format_context_block(result)
            self._recalled_memory_meta = {
                "count": len(result.items),
                "tokens": result.injected_tokens,
                "gate": str((result.debug or {}).get("gate") or ""),
                "ids": [it.item_id for it in result.items],
            }
        except Exception:
            self._recalled_memory_block = ""
            self._recalled_memory_meta = {}

    def _dynamic_context_sections(self) -> dict[str, str]:
        from harness.prompts import memory_block, skills_block
        blocks: dict[str, str] = {}
        # Memory and skills belong here rather than in the system prompt: both can
        # change mid-conversation, and a section update appends instead of
        # rewriting the prefix the server has already processed.
        blocks["memory"] = memory_block(self.cfg, self.ctx.project_workspace, self.work_mode)
        if self._recalled_memory_block:
            blocks["recalled_memory"] = self._recalled_memory_block
        skills = skills_block(self.cfg, self.ctx.project_workspace, self.work_mode)
        if skills:
            blocks["skills"] = skills
        if self.ctx.repo_index and WORK_MODES[self.work_mode].repo_snapshot:
            if self._repo_snapshot_cache is None:
                self._repo_snapshot_cache = "## CURRENT PROJECT SNAPSHOT\n" + self.ctx.repo_index.summary()
            blocks["project"] = self._repo_snapshot_cache
        elif self.ctx.repo_index:
            if self._repo_snapshot_cache is None:
                self._repo_snapshot_cache = "## CURRENT PROJECT DOCUMENT LIBRARY\n" + self.ctx.repo_index.document_catalog()
            blocks["project"] = self._repo_snapshot_cache
        if self.ctx.repo_index:
            instructions = self.ctx.repo_index.instruction_context(self._active_context_paths)
            if instructions:
                blocks["instructions"] = "## ACTIVE PROJECT INSTRUCTIONS\n" + instructions
        if self.ctx.project_workspace:
            from harness.decisions import DecisionStore
            decisions = DecisionStore(self.ctx.project_workspace).context()
            if decisions:
                blocks["decisions"] = decisions
        if self.tools_enabled and self.ctx.task_plan:
            blocks["plan"] = "## OPERATIONAL TASK STATE\n" + self.ctx.task_plan.context_block()
        pinned = self.session.pinned_context_block()
        if pinned:
            blocks["pins"] = pinned
        return blocks

    def _dynamic_context_block(self) -> str:
        return "\n\n".join(self._dynamic_context_sections().values())

    def _context_update(self, messages: list[dict]) -> str:
        prefix = ("[DYNAMIC TASK CONTEXT - section updates; latest value for each section "
                  "supersedes earlier values; empty value clears that section]\n\n")
        previous = {}
        for message in messages:
            content = message.get("content")
            if message.get("role") == "user" and isinstance(content, str) and content.startswith(prefix):
                try:
                    values = json.loads(content[len(prefix):])
                    if isinstance(values, dict):
                        previous.update({k: v for k, v in values.items() if isinstance(v, str)})
                except ValueError:
                    pass
        current = self._dynamic_context_sections()
        updates = {key: current.get(key, "") for key in dict.fromkeys([*previous, *current])
                   if current.get(key, "") != previous.get(key, "")}
        # A plan update must not resend an unchanged, potentially large pinned file.
        return prefix + json.dumps(updates, ensure_ascii=False, indent=2) if updates else ""

    def _api_messages(self) -> list[dict]:
        """Preview the next request without rewriting any previously sent prefix."""
        messages = self.session.to_api_messages(include_pins=False)
        content = self._context_update(messages)
        if content:
            messages.append({
                "role": "user",
                "content": content,
            })
        return messages

    def _request_messages(self) -> list[dict]:
        messages = self._api_messages()
        # Remember the uncorrected size of this request, so the server's own
        # count of it can correct the estimate afterwards.
        self._last_sent = self.session.tokens_for(*self._sent_size(messages),
                                                  image_tokens=self.session.image_tokens())
        # Record what is actually sent. The conversation on disk shows the final
        # state, so anything rewritten in place looks as though it always was that
        # way - which is exactly the case a lost prompt cache needs explained.
        try:
            from harness import request_trace
            request_trace.record(self.session.dir / "requests", messages, step=self._steps)
        except Exception:
            pass
        # Keep the exact context that preceded this response. Removing an ephemeral
        # tail on the next tool step invalidates the cache for the generated reply.
        if messages and messages[-1].get("role") == "user":
            content = messages[-1].get("content", "")
            if (isinstance(content, str) and content.startswith("[DYNAMIC TASK CONTEXT")
                    and (not self.session.messages
                         or self.session.messages[-1].get("content") != content)):
                self.session.add("user", content)
        return messages

    def estimate_context_tokens(self) -> int:
        return sum(self.context_usage_breakdown().values())

    def context_usage_breakdown(self) -> dict[str, int]:
        scale = self.session.token_scale()
        messages = self.session.estimate_context_tokens(include_pins=False)
        dynamic = self.session.tokens_for(
            len(self._context_update(self.session.to_api_messages(include_pins=False))), 0, scale)
        return {"messages": messages, "dynamic": dynamic,
                "tool_schemas": self.session.tokens_for(self._schema_chars(), 0, scale)}

    def _schema_chars(self) -> int:
        """How many characters of tool definitions travel with every request."""
        import json as _json
        try:
            return len(_json.dumps(self.registry.schemas(), ensure_ascii=False))
        except (TypeError, ValueError):
            return 0

    def _sent_size(self, messages: list[dict]) -> tuple[int, int]:
        """Characters and pictures in exactly what is about to be sent.

        Calibration has to compare like with like: the server counts the tool
        definitions too, so they belong in the figure the server's count is
        measured against."""
        import json as _json
        chars = self._schema_chars()
        images = 0
        for message in messages:
            content = message.get("content")
            if isinstance(content, list):
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    if part.get("type") == "text":
                        chars += len(str(part.get("text", "")))
                    elif part.get("type") == "image_url":
                        images += 1
            else:
                chars += len(str(content or ""))
            chars += len(str(message.get("reasoning_content") or message.get("reasoning") or ""))
            if message.get("tool_calls"):
                chars += len(_json.dumps(message["tool_calls"], ensure_ascii=False))
        return chars, images

    def new_task(self, text: str, images: list[Path] | None = None) -> None:
        """Record user input and reset task counters."""
        self.abort_flag.clear()
        self.ctx._web_pages = {}
        self._steps = 0
        self._pending = []
        self._pending_text = ""
        self._tools_used_this_task = 0
        self._tool_steps_since_update = 0
        self._summary_requested = False
        self._overflow_retried = False
        self._malformed_tool_calls = 0
        self._reasoning_loop_retried = False
        self._repo_snapshot_cache = None
        self._tool_call_history = []
        self._cycle_warned_at = -1
        self._next_step_hint = ""
        self._skill_nudge_sent = False
        self._skill_managed_this_task = False
        self.safety.new_task()
        self._publish_next_step("", "")
        self.session.add("user", text, images=images)
        self.ctx.changes.begin_task(text)
        self.ctx.task_plan.begin(text)
        self._active_context_paths = []
        if self.work_mode == "research" and not DOCUMENT_OPERATION_RE.search(text):
            self.ctx.research.begin(text)
        self._save_task_state("running", label=text)
        # Keep the system prompt stable; only append the task protocol when it is not
        # already present in the live visible prefix (avoids repeating ~250 tokens every turn).
        self.refresh_system_prompt()
        self._refresh_recalled_memory(text)
        if self.tools_enabled and self._needs_protocol_note():
            self.session.add("user", self._protocol_note())
        if self.session.meta.get("plan_first"):
            self.session.add("user", PLAN_FIRST_NOTE)

    def resume_task(self, label: str) -> None:
        """Reset agent state over the existing last user message for retry or fork."""
        self.abort_flag.clear()
        self._steps = 0
        self._pending = []
        self._pending_text = ""
        self._tools_used_this_task = 0
        self._tool_steps_since_update = 0
        self._summary_requested = False
        self._overflow_retried = False
        self._malformed_tool_calls = 0
        self._reasoning_loop_retried = False
        self._repo_snapshot_cache = None
        self._tool_call_history = []
        self._cycle_warned_at = -1
        self._skill_nudge_sent = False
        self._skill_managed_this_task = False
        self.safety.new_task()
        self.ctx.changes.begin_task(label)
        self.ctx.task_plan.begin(label)
        self._active_context_paths = []
        self._save_task_state("running", label=label)
        self.refresh_system_prompt()
        self._refresh_recalled_memory(label)
        if self.tools_enabled and self._needs_protocol_note():
            self.session.add("user", self._protocol_note())
        if self.session.meta.get("plan_first"):
            self.session.add("user", PLAN_FIRST_NOTE)

    def steer(self, text: str, images: list[Path] | None = None) -> None:
        """Continue the current task with a user clarification after stopping its stream."""
        self.abort_flag.clear()
        self._pending = []
        self._pending_text = ""
        self._reasoning_loop_retried = False
        self._repo_snapshot_cache = None
        self.session.add("user", text, images=images)
        self._save_task_state("running")
        self.refresh_system_prompt()
        self._refresh_recalled_memory(text)
        if self.tools_enabled and self._needs_protocol_note():
            self.session.add("user", self._protocol_note())

    def _observe_context_paths(self, args: dict | None) -> None:
        if not args:
            return
        for key in ("path", "src", "dst", "cwd"):
            raw = args.get(key)
            if not isinstance(raw, str) or not raw.strip():
                continue
            try:
                path = self.ctx.resolve(raw).resolve()
                path.relative_to(self.ctx.workspace.resolve())
            except (OSError, ValueError):
                continue
            if path not in self._active_context_paths:
                self._active_context_paths.append(path)
        self._active_context_paths = self._active_context_paths[-20:]
        if self.ctx.task_plan:
            self.ctx.task_plan.set_active_paths(
                [str(path) for path in self._active_context_paths])

    def _check_abort(self) -> StepResult | None:
        if self.abort_flag.is_set():
            self._save_task_state("aborted", result="Interrupted by the user.")
            return StepResult(Status.ABORTED, text="Interrupted by the user.")
        limit = self.safety.step_limit()
        if limit is not None and self._steps >= limit:
            self._save_task_state("aborted", result="Agent step limit reached.")
            return StepResult(Status.ABORTED,
                              text=f"Agent limit of {limit} steps reached. "
                                   f"Increase the limit (/autonomy, config agent.max_steps) or submit the task again.")
        return None

    # ------------------------------------------------------------------
    def _execute_calls(self, calls: list[dict], assistant_text: str = "", reasoning: str = "",
                       trailing_notes: list[str] | None = None) -> list[tuple]:
        """Execute tool calls, append their results to the session and return the trace.

        Any advisory `trailing_notes` (loop warning, progress update reminder) are
        attached directly to the final tool result instead of injecting a synthetic
        `role: user` message mid-loop, preserving Qwen3.8 thinking continuity and
        KV cache reuse."""
        # Preserve the assistant tool-call message exactly as returned by the model.
        self.session.add("assistant", assistant_text, tool_calls=calls, reasoning=reasoning)
        prepared = []
        for call in calls:
            name = call["function"]["name"]
            try:
                args = parse_tool_arguments(call["function"]["arguments"])
            except ValueError as e:
                args = None
                parse_error = f"ERROR: {e}"
            else:
                parse_error = None
            prepared.append((call, name, args, parse_error))

        def execute_one(item):
            _, name, args, parse_error = item
            if self.abort_flag.is_set():
                return "Interrupted before execution; no action performed."
            self.emit("tool_start", (name, args))
            return parse_error if parse_error is not None else self.registry.execute(name, args, self.ctx)

        can_parallel = len(prepared) > 1 and all(
            args is not None and self.registry.get(name) is not None
            and bool(self.registry.get(name).parallel_safe)
            for _, name, args, _ in prepared
        )
        if can_parallel:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(4, len(prepared)),
                                    thread_name_prefix="agent-read") as pool:
                results = list(pool.map(execute_one, prepared))
        else:
            results = [execute_one(item) for item in prepared]

        notes_footer = "\n\n" + "\n\n".join(n for n in (trailing_notes or []) if n) if trailing_notes else ""
        trace = []
        last_idx = len(prepared) - 1
        for idx, ((call, name, args, _), result) in enumerate(zip(prepared, results)):
            trace.append((name, args, result))
            self.emit("tool_result", (name, result))
            stored_result = result
            if idx == last_idx and notes_footer:
                from harness.tools.base import ToolOutcome
                if isinstance(result, ToolOutcome):
                    stored_result = ToolOutcome(str(result) + notes_footer, status=result.status, tool=result.tool)
                else:
                    stored_result = str(result) + notes_footer
            self.session.add("tool", stored_result, tool_call_id=call["id"], name=name)
            if name == "read_skill" and args and not str(result).startswith("ERROR"):
                loaded = self.session.meta.setdefault("active_skills", [])
                if args.get("name") and args["name"] not in loaded:
                    loaded.append(args["name"])
                    self.session._save_meta()
            if name == "manage_skill" and not str(result).startswith("ERROR"):
                self._skill_managed_this_task = True
            self._observe_context_paths(args)
            if self.ctx.task_plan:
                self.ctx.task_plan.observe_tool(
                    name, args, result, processes=self.ctx.processes)
            if (self.ctx.code_index and name in
                    {"write_file", "apply_patch", "move_file", "delete_file"}):
                if name in {"write_file", "apply_patch"} and args and args.get("path"):
                    self.ctx.code_index.invalidate(self.ctx.resolve(str(args["path"])))
                else:
                    self.ctx.code_index.invalidate()
            if name in {"write_file", "apply_patch", "move_file", "delete_file", "make_directory", "run_command"}:
                from harness.file_index import invalidate_project_files
                invalidate_project_files(self.ctx.workspace)
        # Attach images produced by screenshot/view_image tools as a user message.
        if self.ctx.pending_images:
            imgs = list(self.ctx.pending_images)
            self.ctx.pending_images.clear()
            self.session.add(
                "user",
                "[The following image(s) were captured/attached by tools - use them for your next step:]",
                images=imgs,
            )
        return trace

    def _summarize_calls(self, calls: list[dict]) -> list[str]:
        out = []
        for c in calls:
            try:
                args = parse_tool_arguments(c["function"]["arguments"])
                short = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in list(args.items())[:4])
            except ValueError:
                short = (c["function"]["arguments"] or "")[:80]
            out.append(f"{c['function']['name']}({short})")
        return out

    # ------------------------------------------------------------------
    def step(self, approve: bool | None = None) -> StepResult:
        """Run one agent step: one model call followed by tool execution.

        Catch unexpected exceptions and return Status.ERROR instead of raising them."""
        try:
            return self._step(approve)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            import traceback
            tail = traceback.format_exc(limit=3).strip().splitlines()
            tail_s = tail[-1][:300] if tail else ""
            self._save_task_state("error", result=f"{type(e).__name__}: {e}")
            return StepResult(Status.ERROR,
                              text=f"{type(e).__name__}: {e}",
                              reasoning=tail_s)

    # ------------------------------------------------------------------
    def _ctx_limit(self) -> int:
        try:
            return self.cfg.context_size()
        except (KeyError, ValueError):
            return 32768

    def _maybe_compress(self, force: bool = False) -> None:
        """Compress at COMPRESS_AT of the context limit, or after an overflow.

        The full history remains available to the UI; the model receives a summary and recent messages. If summarization fails, trim the model view toward half the context budget."""
        limit = self._ctx_limit()
        est = self.estimate_context_tokens()
        if not force and est < int(limit * COMPRESS_AT):
            return
        # Old screenshots are the largest items here and the cheapest to give up,
        # so try them before summarizing away the conversation itself. Both
        # rewrite the processed prompt; this one keeps the text history.
        #
        # Only when the saving is worth that rewrite, though. Measured on the
        # owner's own session: after a first prune of 21 pictures, every later
        # screenshot made exactly one prunable again, and each of those rewrote
        # the prompt from that picture onwards - some 45k tokens, about fifty
        # seconds of reprocessing - to free 1400. Below this bar, summarising is
        # the honest answer instead of a rewrite that pays for nothing.
        _, saving = self.session.prunable_images(keep=IMAGES_KEPT)
        dropped = (self.session.prune_images(keep=IMAGES_KEPT)
                   if saving >= int(limit * PRUNE_WORTH) else 0)
        if dropped:
            est = self.estimate_context_tokens()
            self.emit("info", t("🖼 Older screenshots no longer sent (count: {count}) - context ~{est} tokens",
                                count=dropped, est=est))
            if not force and est < int(limit * COMPRESS_AT):
                return
        # Next, non-destructive observation masking: replace older bulky tool outputs
        # (large file reads, command logs, web fetches) with compact references while
        # keeping user turns, assistant replies, memory, decisions, and full history intact.
        maskable, mask_saving = self.session.prunable_tool_outputs(keep_recent=TOOL_OUTPUTS_KEPT)
        masked = (self.session.prune_tool_outputs(keep_recent=TOOL_OUTPUTS_KEPT)
                  if maskable and (mask_saving >= int(limit * PRUNE_WORTH) or force) else 0)
        if masked:
            est = self.estimate_context_tokens()
            self.emit("info", t("🧹 Masked {count} older large tool output(s) - context ~{est} tokens; originals kept in history",
                                count=masked, est=est))
            if not force and est < int(limit * COMPRESS_AT):
                return
        self.emit("info", t("📦 Context ~{est} tokens (over 85% of {limit}) - summarizing the earlier conversation ...",
                            est=est, limit=limit))
        try:
            from harness.context import summarize_messages
            keep_tokens = int(limit * KEEP_FRACTION)
            cut = self.session.compression_cut(keep_tokens=keep_tokens)
            if cut is None:
                self.session.trim_to_budget(int(limit * 0.5))
                new_est = self.estimate_context_tokens()
                self.refresh_system_prompt()
                if new_est >= int(limit * COMPRESS_AT):
                    # A no-op trim must not read as success - "trimmed: 171262 to
                    # 171262" once meant nothing happened at all. Say what to do.
                    self.emit("info", t(
                        "Context is nearly full and automatic shortening has no room left. "
                        "Continue in a new chat (or use /handoff) to keep working comfortably."))
                else:
                    self.emit("info", t("📦 Context trimmed: ~{est} to ~{new} tokens",
                                        est=est, new=new_est))
                return
            start = self.session.compression["cut"] if self.session.compression else (
                1 if self.session.messages and self.session.messages[0].get("role") == "system" else 0
            )
            # Summarize exactly the range removed from the model view by the new cut.
            if self.session.compression:
                to_summarize = ([{"role": "user",
                                  "content": "Previous compression summary:\n" + self.session.compression["summary"]}]
                                + self.session.messages[start:cut])
            else:
                to_summarize = self.session.messages[start:cut]
            summary = summarize_messages(
                self.llm, to_summarize, should_stop=self.abort_flag.is_set)
            ok = self.session.compress_to_summary(summary, keep_tokens=keep_tokens, cut=cut)
            if not ok:
                self.session.trim_to_budget(int(limit * 0.5))
            new_est = self.estimate_context_tokens()
            # Refresh current persistent memory after compression.
            self.refresh_system_prompt()
            kept = sum(self.session._msg_tokens(m) for m in
                       self.session.messages[self.session.compression["cut"]:]
                       ) if self.session.compression else 0
            self.emit("info", t("📦 Context compressed: ~{est} to ~{new} tokens - kept ~{kept} of recent work; the full history is kept",
                                est=est, new=new_est, kept=kept))
        except Exception as e:
            if self.abort_flag.is_set():
                return
            self.session.trim_to_budget(int(limit * 0.5))
            self.emit("info", t("📦 Summarization failed ({error}) - applied a hard trim",
                                error=f"{type(e).__name__}: {e}"))

    def _step(self, approve: bool | None = None) -> StepResult:
        # 1) Pending confirmations.
        if self._pending:
            if approve is None:
                self._save_task_state("waiting_confirmation", pending_calls=self._pending)
                return StepResult(Status.NEEDS_CONFIRMATION,
                                  pending_calls=self._pending,
                                  pending_summary=self._summarize_calls(self._pending),
                                  text=self._pending_text)
            if not approve:
                calls = self._pending
                self._pending = []
                pending_text = self._pending_text
                self._pending_text = ""
                self.session.add("assistant", pending_text, tool_calls=calls)
                for c in calls:
                    self.session.add("tool", "User DECLINED this action. Do not retry it; "
                                             "ask the user or propose an alternative.",
                                     tool_call_id=c["id"], name=c["function"]["name"])
                self._save_task_state("running")
                return StepResult(Status.CONTINUE, text="The user declined the action.")
            calls = self._pending
            self._pending = []
            pending_text = self._pending_text
            self._pending_text = ""
            self.safety.mark_confirmed()
            if (self.tools_enabled
                    and not self._skill_nudge_sent
                    and not self._skill_managed_this_task
                    and self._tools_used_this_task >= MIN_TOOLS_FOR_SKILL_HINT
                    and self._steps >= MIN_STEPS_FOR_SKILL_HINT
                    and self.registry.get("manage_skill") is not None):
                self._skill_nudge_sent = True
                trailing_notes.append(SKILL_DISTILLATION_NOTE)
            trace = self._execute_calls(calls, pending_text)
            self._save_task_state("running")
            return StepResult(Status.CONTINUE, tool_trace=trace)

        # 2) Check cancellation and step limits.
        stop = self._check_abort()
        if stop:
            return stop

        # 2b) Compress an oversized conversation.
        self._maybe_compress()
        stop = self._check_abort()
        if stop:
            return stop

        # Research planning runs inline in the model's own thinking/first step rather than via
        # an out-of-band plan_research() request: a separate 2-message call with different system
        # prompt and tools=None evicts the entire conversation KV cache on single-slot servers
        # (seppia, llama-server, infernix) and plans blindly without conversation history.

        # 3) Model call; discussion mode also has memory tools.
        tools = self.registry.schemas() if self.registry.names() else None
        visible = NextStepStreamFilter()
        # Some models draft the tag in their reasoning first; the reasoning panel hides it too.
        thought = NextStepStreamFilter()

        def show_text(text: str) -> None:
            shown = visible.feed(text)
            if shown:
                self.emit("text", shown)

        def show_reasoning(text: str) -> None:
            shown = thought.feed(text)
            if shown:
                self.emit("reasoning", shown)

        try:
            res = self.llm.stream(
                self._request_messages(),
                tools=tools,
                on_text=show_text,
                on_reasoning=show_reasoning,
                on_tool_delta=lambda name, args: self.emit("tool_delta", (name, args)),
                on_prompt_progress=lambda progress: self.emit("prompt_progress", progress),
                should_stop=self.abort_flag.is_set,
                may_abort_prefill=self.may_abort_prefill,
            )
        except KeyboardInterrupt:
            raise
        except Exception as e:
            # Context overflow: compress immediately and retry once per task.
            if not self._overflow_retried and OVERFLOW_RE.search(str(e)):
                self._overflow_retried = True
                self.emit("info", t("Context overflow: compressing and retrying..."))
                self._maybe_compress(force=True)
                return StepResult(Status.CONTINUE,
                                  text="The context was compressed after an overflow; continuing the task.")
            malformed = getattr(self, "_malformed_tool_calls", 0)
            if MALFORMED_TOOL_CALL_RE.search(str(e)) and malformed < MALFORMED_TOOL_CALL_RETRIES:
                # Silent and advisory (owner's choice, 2026-10-06): the model gets
                # another try with the reason as an internal note, the user sees
                # the task go on, and a readable reply resets the count.
                self._malformed_tool_calls = malformed + 1
                self.session.add("user", MALFORMED_TOOL_CALL_NOTE.format(detail=str(e)[:200]))
                self._save_task_state("running")
                return StepResult(Status.CONTINUE,
                                  text="The model's tool call could not be read; it was asked to repeat it.")
            self._save_task_state("error", result=f"LLM error: {type(e).__name__}: {e}")
            return StepResult(Status.ERROR, text=f"LLM error: {type(e).__name__}: {e}")

        self._steps += 1
        tail = thought.flush()
        if tail:
            self.emit("reasoning", tail)
        tail = visible.flush()
        if tail:
            self.emit("text", tail)
        # The model's running guess at the user's next instruction travels at the
        # end of its replies; keep the latest one and show the reply without it.
        # A draft in the reasoning is only hidden: the reply's own tag is the guess.
        res.reasoning, _ = split_next_step(res.reasoning)
        res.content, hint = split_next_step(res.content)
        if hint:
            self._next_step_hint = hint
            self._publish_next_step(hint, "model")

        if getattr(res, "usage", None):
            self.session.meta["last_usage"] = res.usage
            self.session._save_meta()
            # The server has just told us exactly how long that prompt was. Use it:
            # an estimate that disagrees with the measurement is the reason the
            # context figure beside the composer drifted away from the one shown
            # while the prompt was being read.
            prompt_tokens = 0
            try:
                prompt_tokens = int((res.usage or {}).get("prompt_tokens") or 0)
            except (AttributeError, TypeError, ValueError):
                prompt_tokens = 0
            if prompt_tokens:
                self.session.calibrate_tokens(prompt_tokens, getattr(self, "_last_sent", 0))
            self.emit("usage", res.usage)

        if getattr(res, "reasoning_loop_detected", False) and not res.stopped:
            reason = getattr(res, "reasoning_loop_reason", "") or "verbatim"
            overthinking = reason in ("circling", "overthinking")
            if not self._reasoning_loop_retried:
                self._reasoning_loop_retried = True
                info_msg = ("Thinking took too long; retrying concisely..." if overthinking
                            else "Repetitive thinking loop interrupted; retrying concisely...")
                self.emit("info", t(info_msg))
                self.session.add("user", OVERTHINKING_NOTE if overthinking else THINKING_LOOP_NOTE)
                self._save_task_state("running")
                return StepResult(Status.CONTINUE, text=info_msg)
            err_msg = ("Model spent too long reasoning without producing an answer." if overthinking
                       else "Model repeated its internal reasoning in a loop.")
            self._save_task_state("error", result=err_msg)
            return StepResult(Status.ERROR, text=err_msg)

        if res.stopped:
            if (res.content or "").strip():
                self.session.add("assistant", res.content, reasoning=res.reasoning)
            self._save_task_state("aborted", result="Stopped by the user.")
            return StepResult(Status.ABORTED, text="Stopped by the user.",
                              reasoning=res.reasoning)

        # Catch leaked raw <tool_call> markup in plain text (llama.cpp / Infernix when
        # the model emits malformed XML tool syntax that the server could not parse).
        if not res.has_tool_calls and self.registry.names():
            from harness.context import looks_like_tool_call
            if looks_like_tool_call(res.content or ""):
                malformed = getattr(self, "_malformed_tool_calls", 0)
                if malformed < MALFORMED_TOOL_CALL_RETRIES:
                    self._malformed_tool_calls = malformed + 1
                    self.session.add(
                        "user",
                        MALFORMED_TOOL_CALL_NOTE.format(detail="raw tool-call markup emitted in text"),
                    )
                    self._save_task_state("running")
                    return StepResult(Status.CONTINUE,
                                      text="The model's tool call could not be read; it was asked to repeat it.")
        self._malformed_tool_calls = 0

        # 4) tool calls?
        if res.has_tool_calls:
            call_sig = "|".join(
                f"{c['function']['name']}:{c['function'].get('arguments', '').strip()}"
                for c in res.tool_calls
            )
            self._tool_call_history.append(call_sig)

            loop_warning = None
            history = self._tool_call_history
            cycle = repeated_cycle(history)
            if len(history) >= 2 and history[-1] == history[-2]:
                loop_warning = (
                    "[LOOP WARNING] You just repeated the exact same tool call as in the previous step. "
                    "Compare its result with the previous result. Polling an active process may be useful; "
                    "if nothing is progressing, consider a different approach and explain the situation."
                )
            elif cycle and len(history) - self._cycle_warned_at >= cycle * LOOP_CYCLE_REPEATS:
                # Once per full set of repeats, not on every step of the same cycle.
                self._cycle_warned_at = len(history)
                names = ", ".join(step.split(":", 1)[0] for step in history[-cycle:])
                loop_warning = (
                    f"[LOOP WARNING] Your last {cycle * LOOP_CYCLE_REPEATS} tool steps repeat the same cycle of "
                    f"{cycle} ({names}). Check whether the cycle is making progress; if it is not, take a "
                    "different approach, or finish and explain what is blocking you."
                )

            risky = []
            for c in res.tool_calls:
                tool = self.registry.get(c["function"]["name"])
                if tool is None:
                    risky.append(c)
                    continue
                # Classify risk dynamically, including read-only shell commands.
                risk = tool.risk
                risk_for = getattr(tool, "risk_for", None)
                if risk_for is not None:
                    try:
                        args = parse_tool_arguments(c["function"]["arguments"])
                        risk = risk_for(args)
                    except ValueError:
                        risk = Risk.WRITE
                if self.safety.needs_confirmation(risk):
                    risky.append(c)
            if risky:
                self._pending = res.tool_calls
                self._pending_text = res.content or ""
                self._save_task_state("waiting_confirmation", pending_calls=self._pending)
                return StepResult(Status.NEEDS_CONFIRMATION,
                                  pending_calls=res.tool_calls,
                                  pending_summary=self._summarize_calls(res.tool_calls),
                                  text=res.content,
                                  reasoning=res.reasoning)
            trailing_notes: list[str] = []
            if loop_warning:
                trailing_notes.append(loop_warning)
            if (res.content or "").strip():
                self._tool_steps_since_update = 0
            else:
                self._tool_steps_since_update += 1
                if self._tool_steps_since_update >= TOOL_STEPS_BEFORE_UPDATE:
                    self._tool_steps_since_update = 0
                    trailing_notes.append(PROGRESS_NOTE)
            if (self.tools_enabled
                    and not self._skill_nudge_sent
                    and not self._skill_managed_this_task
                    and self._tools_used_this_task >= MIN_TOOLS_FOR_SKILL_HINT
                    and self._steps >= MIN_STEPS_FOR_SKILL_HINT
                    and self.registry.get("manage_skill") is not None):
                self._skill_nudge_sent = True
                trailing_notes.append(SKILL_DISTILLATION_NOTE)
            trace = self._execute_calls(
                res.tool_calls, res.content or "", reasoning=res.reasoning,
                trailing_notes=trailing_notes or None,
            )
            self._tools_used_this_task += len(trace)
            self._save_task_state("running")
            return StepResult(Status.CONTINUE, text=res.content, tool_trace=trace,
                              reasoning=res.reasoning)

        # 5) Final response and structured-summary enforcement.
        if self.work_mode == "research":
            run = self.ctx.research.current()
            if run and run.get("status") == "collecting" and run.get("sources") \
                    and _looks_structured(res.content or ""):
                # The model wrote its own report: it is the one answer and the run's
                # synthesis, instead of a second report from the ledger (owner, 2026-10-08).
                self.ctx.research.complete(res.content)
            elif run and run.get("status") == "collecting" and run.get("sources"):
                if (res.content or "").strip():
                    self.session.add("assistant", res.content, reasoning=res.reasoning)
                self.emit("info", t("Preparing the final synthesis from all loaded sources..."))
                try:
                    res.content = synthesize_research(
                        self.llm, run, should_stop=self.abort_flag.is_set,
                        on_text=lambda text: self.emit("text", text),
                        on_reasoning=lambda text: self.emit("reasoning", text),
                        save_progress=self.ctx.research._save)
                    self.ctx.research.complete(res.content)
                except GenerationStopped as exc:
                    if exc.text:
                        self.session.add("assistant", exc.text)
                    self._save_task_state("aborted", result="Stopped by the user.")
                    return StepResult(Status.ABORTED, text="Stopped by the user.")
                except Exception as exc:
                    self._save_task_state("error", result=str(exc))
                    return StepResult(
                        Status.ERROR,
                        text=f"Research synthesis failed: {type(exc).__name__}: {exc}",
                    )
        if (self.tools_enabled
                and self.work_mode == "development"
                and self.ctx.task_plan
                and not self.ctx.task_plan.review_nudged()):
            readiness = self.ctx.task_plan.readiness(self._task_changed_files())
            if readiness:
                if (res.content or "").strip():
                    self.session.add("assistant", res.content, reasoning=res.reasoning)
                self.ctx.task_plan.mark_review_nudged()
                self.session.add(
                    "user", COMPLETION_REVIEW_NOTE.format(issues="; ".join(readiness)))
                self._save_task_state("running")
                return StepResult(Status.CONTINUE, text=res.content, reasoning=res.reasoning)
        # A summary only where the task changed files: a search or a read already
        # answered, and asking again repeated the answer (owner, 2026-10-08).
        if (self.tools_enabled
                and self._tools_used_this_task >= MIN_TOOLS_FOR_SUMMARY
                and not self._summary_requested
                and not _looks_structured(res.content or "")
                and self._task_changed_files()):
            self._summary_requested = True
            self.session.add("assistant", res.content, reasoning=res.reasoning)
            note = WRITING_SUMMARY_NOTE if self.work_mode == "writing" else SUMMARY_NOTE
            self.session.add("user", self._with_next_step(note))
            self._save_task_state("running")
            return StepResult(Status.CONTINUE, text=res.content, reasoning=res.reasoning)
        content, changes = (self.ctx.changes.change_card(res.content)
                            if self.ctx.changes else (res.content, []))
        from harness.test_fix import split_test_report
        content, checks = split_test_report(content)
        self.session.add("assistant", content, reasoning=res.reasoning,
                         changes=changes, checks=checks or None)
        self._settle_next_step(hint, content, checks)
        self._save_task_state("complete", result=content)
        return StepResult(Status.FINAL, text=content, reasoning=res.reasoning)

    def _task_changed_files(self) -> bool:
        summary = self.ctx.changes.summary() if self.ctx.changes else {"files": []}
        return any(item.get("changed") for item in summary.get("files", []))

    def _with_next_step(self, note: str) -> str:
        """A note that says how the reply ends also names the next-step line; models
        otherwise end with the note's own last section and drop the suggestion."""
        return f"{note} {NEXT_STEP_CLOSING}" if next_step_enabled(self.cfg) else note

    def _protocol_note(self) -> str:
        note = WRITING_PROTOCOL_NOTE if self.work_mode == "writing" else TASK_PROTOCOL_NOTE
        return self._with_next_step(note)

    def _needs_protocol_note(self) -> bool:
        """True when the current mode's task protocol is not yet in the live visible prefix."""
        expected = self._protocol_note()
        for msg in self.session._view_messages():
            if msg.get("role") == "user" and msg.get("content") == expected:
                return False
        return True

    def _publish_next_step(self, text: str, source: str) -> None:
        """Keep the composer's suggestion with the chat and tell the interface."""
        current = self.session.meta.get("next_step") or {}
        if (current.get("text") or "") == text:
            return
        if text and not next_step_enabled(self.cfg):
            text = ""
            if not current.get("text"):
                return
        record = {"text": text, "source": source, "updated": time.time(),
                  "run_id": getattr(self.session, "run_id", None)} if text else None
        self.session.meta["next_step"] = record
        self.session._save_meta()
        self.emit("next_step", record)

    def _settle_next_step(self, final_hint: str, content: str, checks: list[dict]) -> None:
        """The suggestion a finished task leaves: the final reply's own guess first,
        then what the task's state shows is still open, then the latest earlier guess."""
        if final_hint or not next_step_enabled(self.cfg):
            return
        plan = self.ctx.task_plan.load() if self.tools_enabled and self.ctx.task_plan else {}
        derived = derive_next_step(plan, checks, content)
        if derived:
            self._publish_next_step(derived, "task")
        elif self._next_step_hint:
            self._publish_next_step(self._next_step_hint, "model")

    @property
    def has_resumable_task(self) -> bool:
        return self.session.load_task_state().get("status") in (
            "running", "waiting_confirmation")

    def _save_task_state(self, status: str, *, label: str | None = None,
                         pending_calls: list | None = None,
                         result: str | None = None) -> None:
        previous = self.session.load_task_state()
        self.session.save_task_state({
            "status": status,
            "label": previous.get("label", "") if label is None else label[:300],
            "work_mode": self.work_mode,
            "steps": self._steps,
            "pending_calls": list(self._pending if pending_calls is None else pending_calls),
            "pending_text": self._pending_text,
            "result": result,
        })

    # ------------------------------------------------------------------
    def run(self, text: str, images: list[Path] | None = None,
            confirm_cb: Callable[[list[str]], bool] | None = None,
            max_rounds: int | None = None) -> Generator[StepResult, None, None]:
        """TUI convenience iterator for an entire task, using confirm_cb for approvals."""
        self.new_task(text, images)
        rounds = 0
        while max_rounds is None or rounds < max_rounds:
            rounds += 1
            result = self.step()
            if result.status is Status.NEEDS_CONFIRMATION:
                if confirm_cb is None:
                    approved = True  # Do not approve destructive actions without a confirmation callback.
                else:
                    approved = confirm_cb(result.pending_summary)
                result = self.step(approve=approved)
                yield result
                continue
            yield result
            if result.status is not Status.CONTINUE:
                return


def build_registry(mode: str, work_mode: str | None = None, cfg=None) -> ToolRegistry:
    """Build the tool registry for the selected work mode.

    Every mode can read/write files and view images: research and discussion also need sources and saved results. Repository, Git and shell tools are limited to Development and Computer modes.

    cfg is optional because several callers only want the names. Without it the
    tools that depend on a setting are left out, which is the safe direction: a
    tool in the schema is a promise to the model."""
    from harness.tools import browser, code, computer, context, documents, fs, git, history, memory, script, search, semantic, shell, skills, task, vision, web
    selected = normalize_work_mode(work_mode, mode)
    reg = ToolRegistry()
    if cfg is not None:
        from harness import openart, vividia
        if openart.enabled(cfg):
            from harness.tools import imagegen
            imagegen.register_image_tools(reg)
        if vividia.enabled(cfg):
            from harness.tools import vividia as vividia_tools
            vividia_tools.register_vividia_tools(reg)
    memory.register_memory_tools(reg)  # Discussion mode includes memory tools.
    history.register_history_tools(reg)
    web.register_web_tools(reg)        # Web search and fetching are available in every mode.
    search.register_search_tools(reg)  # FTS5 project search is available in every mode.
    if cfg is None or cfg.data.get("_semantic_search"):
        semantic.register_semantic_tools(reg)
    else:
        reg.register_alias("semantic_search", semantic.SemanticSearchTool())
    context.register_context_tools(
        reg, include_project_docs=(selected in ("discussion", "research", "writing")),
    )
    skills.register_skill_tools(reg)
    script.register_script_tools(reg)
    documents.register_document_tools(reg)
    fs.register_fs_tools(reg)          # File reading and writing are available in every mode.
    vision.register_vision_tools(reg)  # Image viewing is available in every mode.
    if selected in ("discussion", "research", "writing"):
        if selected == "writing":
            task.register_task_tools(reg)
        return reg
    task.register_task_tools(reg)
    context.register_coding_context_tools(reg)
    browser.register_browser_tools(reg)
    code.register_code_tools(reg)
    git.register_git_tools(reg)
    shell.register_shell_tools(reg)
    if selected == "computer":
        computer.register_computer_tools(reg)
    return reg
