"""Agent tool infrastructure."""
from __future__ import annotations

import json
import re
import time
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from harness.safety import Risk

MAX_INLINE_TOOL_OUTPUT_CHARS = 24_000
SPILLOVER_PREVIEW_CHARS = 18_000
_SAFE_TOOL_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass
class AgentContext:
    """Shared context passed to tools during execution."""

    cfg: Any                       # harness.config.Config
    session: Any                   # harness.session.Session
    workspace: Path = field(default_factory=Path.cwd)
    project_workspace: Path | None = None
    work_mode: str = "development"
    pending_images: list[Path] = field(default_factory=list)  # Images to attach to the next message.
    changes: Any = None            # harness.changes.ChangeJournal
    processes: Any = None          # harness.processes.ProcessManager
    repo_index: Any = None         # harness.repo_index.RepoIndex
    research: Any = None           # harness.research.ResearchLedger
    task_plan: Any = None          # harness.task_plan.TaskPlanStore
    browser: Any = None            # harness.browser.BrowserSession
    code_index: Any = None         # harness.code_index.CodeIndex
    registry: Any = None           # harness.tools.base.ToolRegistry (bound by Agent for RPC batching)
    abort_flag: Any = None         # threading.Event shared with the active agent run
    file_read_hashes: dict[str, str] = field(default_factory=dict)  # path -> sha256 when last read

    def resolve(self, path: str) -> Path:
        """Resolve relative paths against the workspace and preserve absolute paths."""
        p = Path(path)
        return p if p.is_absolute() else (self.workspace / p)


def _coerce_value(value: Any, spec: dict[str, Any]) -> Any:
    """Coerce common local-model JSON typing slips according to a parameter schema."""
    if value is None or not isinstance(spec, dict):
        return value
    expected = spec.get("type")
    if isinstance(expected, list):
        non_null = [t for t in expected if t != "null"]
        expected = non_null[0] if len(non_null) == 1 else None
    if expected == "integer":
        if isinstance(value, bool):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str):
            stripped = value.strip()
            if re.fullmatch(r"[+-]?\d+", stripped):
                return int(stripped)
            if re.fullmatch(r"[+-]?\d+\.0+", stripped):
                return int(float(stripped))
    elif expected == "number":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            stripped = value.strip()
            try:
                num = float(stripped)
                if num == num and abs(num) != float("inf"):
                    return num
            except ValueError:
                pass
    elif expected == "boolean":
        if isinstance(value, str):
            low = value.strip().lower()
            if low in ("true", "1", "yes"):
                return True
            if low in ("false", "0", "no"):
                return False
        elif isinstance(value, int) and value in (0, 1):
            return bool(value)
    elif expected == "array":
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        value = parsed
                except ValueError:
                    pass
            elif stripped and isinstance(spec.get("items"), dict) and spec["items"].get("type") == "string":
                return [stripped]
        if isinstance(value, list) and isinstance(spec.get("items"), dict):
            return [_coerce_value(item, spec["items"]) for item in value]
    elif expected == "object":
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("{") and stripped.endswith("}"):
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, dict):
                        return parsed
                except ValueError:
                    pass
    elif expected == "string":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
    return value


def coerce_tool_arguments(arguments: dict[str, Any], parameters: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow copy of arguments with schema-declared types gently normalized."""
    if not isinstance(arguments, dict) or not isinstance(parameters, dict):
        return arguments
    coerced = dict(arguments)
    for key, spec in parameters.items():
        if key in coerced:
            coerced[key] = _coerce_value(coerced[key], spec)
    return coerced


def spill_large_output(
    text: str,
    ctx: AgentContext | None,
    tool_name: str,
    *,
    max_inline: int = MAX_INLINE_TOOL_OUTPUT_CHARS,
    preview_chars: int = SPILLOVER_PREVIEW_CHARS,
) -> str:
    """Persist oversized tool output to session/tool-outputs/ so nothing is lost on truncation."""
    if len(text) <= max_inline:
        return text
    if "tool-outputs/" in text or "full log saved" in text:
        return text
    session_dir = getattr(getattr(ctx, "session", None), "dir", None)
    if session_dir is None:
        return truncate(text, limit=preview_chars, label=tool_name or "output")
    try:
        out_dir = Path(session_dir) / "tool-outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_tool = _SAFE_TOOL_NAME_RE.sub("_", str(tool_name or "tool")).strip("_")[:32] or "tool"
        filename = f"{time.strftime('%Y%m%d-%H%M%S')}-{safe_tool}-{uuid.uuid4().hex[:6]}.txt"
        path = out_dir / filename
        path.write_text(text, encoding="utf-8", errors="replace")
    except OSError:
        return truncate(text, limit=preview_chars, label=tool_name or "output")
    total_lines = text.count("\n") + 1
    preview = truncate(text, limit=preview_chars, label=f"{tool_name} output")
    return (
        f"{preview}\n\n"
        f"[Full output ({len(text):,} chars, {total_lines:,} lines) saved to tool-outputs/{filename} — "
        f"inspect or search it with read_tool_output(name={filename!r}, ...) or run_tool_script.]"
    )


class Tool:
    name: str = ""
    description: str = ""
    parameters: dict = {}          # JSON Schema properties.
    risk: Risk = Risk.SAFE
    required: list[str] = []
    parallel_safe: bool = False

    def run(self, ctx: AgentContext, **kwargs) -> str:
        raise NotImplementedError

    # ------------------------------------------------------------------
    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters,
                    **({"required": self.required} if self.required else {}),
                },
            },
        }


class ToolOutcome(str):
    """String-compatible result with a machine-readable execution outcome."""
    def __new__(cls, text, *, status="completed", tool=""):
        value = super().__new__(cls, str(text))
        value.status = status
        value.tool = tool
        return value


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._aliases: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def register_alias(self, name: str, tool: Tool) -> None:
        """Register a callable legacy tool name without bloating the schema sent to the model."""
        self._aliases[name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name) or self._aliases.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def all_callable_names(self) -> list[str]:
        return list(dict.fromkeys([*self._tools, *self._aliases]))

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self._tools.values()]

    # ------------------------------------------------------------------
    def execute(self, name: str, arguments: dict, ctx: AgentContext, *, spill: bool = True) -> str:
        """Execute a tool and return exceptions as text the model can respond to."""
        tool = self.get(name)
        if tool is None:
            return ToolOutcome(f"ERROR: Unknown tool '{name}'. Available: {', '.join(self.names())}", status="error", tool=name)
        normalized = coerce_tool_arguments(arguments, tool.parameters)
        try:
            result = tool.run(ctx, **normalized)
            status = result.status if isinstance(result, ToolOutcome) else (
                "error" if str(result).startswith("ERROR") else "completed"
            )
            text = str(result)
            if spill and name != "read_tool_output":
                text = spill_large_output(text, ctx, name)
            return ToolOutcome(text, status=status, tool=name)
        except TypeError as e:
            return ToolOutcome(f"ERROR: Invalid arguments for {name}: {e}", status="error", tool=name)
        except Exception as e:
            tb = traceback.format_exc(limit=3)
            return ToolOutcome(f"ERROR in {name}: {type(e).__name__}: {e}\n{tb}", status="error", tool=name)


def truncate(text: str, limit: int = 20000, label: str = "output",
             head_ratio: float = 0.35) -> str:
    """Truncate output while retaining both its beginning and end.

    This preserves errors, test results and stack traces commonly found at the end of logs."""
    if len(text) <= limit:
        return text
    head_len = int(limit * head_ratio)
    tail_len = max(0, limit - head_len)
    head = text[:head_len]
    tail = text[-tail_len:] if tail_len > 0 else ""
    omitted = len(text) - (head_len + tail_len)
    omitted_lines = text[head_len:len(text) - tail_len].count("\n")
    lines_info = f"~{omitted_lines} lines / " if omitted_lines > 0 else ""
    return f"{head}\n\n... [{label} truncated: {lines_info}{omitted:,} chars omitted] ...\n\n{tail}"
