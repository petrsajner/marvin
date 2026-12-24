"""Streaming OpenAI-compatible client for llama-server, Strata and Infernix, with tools and reasoning support."""
from __future__ import annotations

import json
import re
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from openai import OpenAI

from harness.config import Config

@dataclass
class AssistantResult:
    content: str = ""
    reasoning: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    stopped: bool = False
    reasoning_loop_detected: bool = False
    reasoning_loop_reason: str = ""
    usage: dict = field(default_factory=dict)

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


_BASE_SELF_DOUBT_PATTERN = (
    r"(?:^|[\n.!?]\s*)(?:"
    r"wait\b|hold on\b|actually[, ]|on second thought\b|no[, ] wait\b|hmm\b|"
    r"let me (?:re-?check|re-?read|double[- ]check|reconsider|verify again|think again)\b)"
)


def _self_doubt_regex() -> re.Pattern[str]:
    from harness.i18n import locale_data
    extra = str(locale_data("thinking_circling_pattern", "") or "").strip()
    pattern = f"{_BASE_SELF_DOUBT_PATTERN}|{extra}" if extra else _BASE_SELF_DOUBT_PATTERN
    return re.compile(pattern, re.IGNORECASE)


class ReasoningLoopGuard:
    """Detect runaway or repetitive reasoning inside a local model's <think> stream.

    Always detects 4x consecutive verbatim repetition after `min_chars`.
    When configured via `for_effort()` for `low`, `medium`, or `high` effort,
    also detects non-verbatim self-doubt circling and enforces a generous soft
    character ceiling so fast modes never stall in multi-minute overthinking.
    Explicit `xhigh` (Deep) keeps only the exact verbatim-loop detector."""

    _DOUBT_RE: re.Pattern[str] | None = None

    def __init__(self, *, min_chars: int = 6000, window: int = 180, repeats: int = 4,
                 max_chars: int = 0, doubt_min_chars: int = 0, max_doubts: int = 0) -> None:
        self.min_chars = min_chars
        self.window = window
        self.repeats = repeats
        self.max_chars = max_chars
        self.doubt_min_chars = doubt_min_chars
        self.max_doubts = max_doubts
        self._buf = ""
        self._total = 0
        self._since_check = 0
        self._doubt_tail = ""
        self._doubt_count = 0
        self.triggered = False
        self.reason = ""

    @classmethod
    def for_effort(cls, effort: str | None, *, model: dict | None = None) -> ReasoningLoopGuard:
        custom = ((model or {}).get("reasoning_loop_limits") or {}).get(effort or "")
        if effort == "low":
            defaults = {"min_chars": 4000, "window": 180, "repeats": 4,
                        "max_chars": 9000, "doubt_min_chars": 4500, "max_doubts": 10}
            return cls(**{**defaults, **(custom or {})})
        if effort in ("medium", "high"):
            defaults = {"min_chars": 6000, "window": 180, "repeats": 4,
                        "max_chars": 26000, "doubt_min_chars": 12000, "max_doubts": 18}
            return cls(**{**defaults, **(custom or {})})
        return cls()

    def feed(self, chunk: str) -> bool:
        if not chunk or self.triggered:
            return self.triggered
        self._total += len(chunk)
        self._since_check += len(chunk)
        keep = max(self.window * (self.repeats + 2), 2048)
        self._buf = (self._buf + chunk)[-keep:]
        if self.max_doubts:
            if ReasoningLoopGuard._DOUBT_RE is None:
                ReasoningLoopGuard._DOUBT_RE = _self_doubt_regex()
            prefix_len = len(self._doubt_tail)
            combined = self._doubt_tail + chunk
            for match in ReasoningLoopGuard._DOUBT_RE.finditer(combined):
                if match.end() > prefix_len:
                    self._doubt_count += 1
            self._doubt_tail = combined[-48:]
            if self._total >= self.doubt_min_chars and self._doubt_count >= self.max_doubts:
                self.triggered = True
                self.reason = "circling"
                return True
        if self.max_chars and self._total >= self.max_chars:
            self.triggered = True
            self.reason = "overthinking"
            return True
        if self._total < self.min_chars or self._since_check < 120:
            return False
        self._since_check = 0
        norm = " ".join(self._buf.split())
        if len(norm) < self.window * self.repeats:
            return False
        # Check whether any period P in [40..window] repeats `repeats` consecutive times at the tail.
        tail = norm[-(self.window * self.repeats):]
        for period in range(40, self.window + 1):
            span = period * self.repeats
            if len(tail) < span:
                break
            unit = tail[-period:]
            if len(set(unit)) < 8:
                continue
            if tail[-span:] == unit * self.repeats:
                self.triggered = True
                self.reason = "verbatim"
                return True
        return False


REASONING_EFFORTS = ("max", "xhigh", "high", "medium", "low")
SENTENCE_END_RE = re.compile(r"[.!?…](?:[\"'»”\)\]]*)\s*$")


def _backend(cfg: Config) -> str:
    try:
        return cfg.backend()
    except (AttributeError, KeyError, ValueError):
        return "llama"


def _backend_fields(cfg: Config) -> dict:
    """Request fields one backend needs and the other must not get."""
    if _backend(cfg) == "strata":
        # -1 is "the rest of the context", as llama-server does without a cap. Sent
        # explicitly, so defaults saved from Strata's own web page never apply.
        return {"max_tokens": -1}
    return {}


def resolve_reasoning_effort(cfg: Config, raw_effort: str | None = None,
                             *, work_mode: str | None = None) -> str | None:
    """Resolve the active reasoning effort for the model and work mode.

    "auto" looks up the model's `auto_reasoning_by_mode` map (e.g. Qwen4 and
    Mistral 5 Nano use `low` for Discussion/Writing and `high` for
    Research/Development/Computer), falling back to `xhigh` for models without a
    per-mode map so existing behavior stays unchanged."""
    model = cfg.model()
    if not cfg.data.get("thinking", True):
        return "low" if model.get("always_thinking") else None
    if not model.get("supports_reasoning_effort", True):
        return None
    effort = cfg.data.get("reasoning_effort") if raw_effort is None else raw_effort
    if effort == "auto":
        mode = str(work_mode or cfg.data.get("work_mode") or "discussion").strip().lower()
        by_mode = model.get("auto_reasoning_by_mode") or {}
        effort = by_mode.get(mode, "xhigh")
    allowed = tuple(model.get("reasoning_efforts") or REASONING_EFFORTS)
    if effort == "xhigh" and "xhigh" not in allowed and "max" in allowed:
        effort = "max"
    elif effort == "max" and "max" not in allowed and "xhigh" in allowed:
        effort = "xhigh"
    elif effort == "high" and "high" not in allowed and "xhigh" in allowed:
        effort = "xhigh"
    elif effort == "medium" and "medium" not in allowed and "high" in allowed:
        effort = "high"
    return effort if effort in allowed else None


def _template_kwargs(cfg: Config, *, thinking: bool | None = None) -> dict:
    """Configure thinking and reasoning effort for the active model and backend."""
    model = cfg.model()
    effective_thinking = cfg.data.get("thinking", True) if thinking is None else bool(thinking)
    top_level = model.get("reasoning_effort_param") == "top_level"
    if model.get("always_thinking"):
        # Always-reasoning models (e.g. Mistral 5 on Infernix) reject enable_thinking=False
        # and reasoning_effort="none"; map off and summarization requests to lowest effort.
        effort = "low" if not effective_thinking else (resolve_reasoning_effort(cfg) or "low")
        return {"reasoning_effort": effort} if top_level else {"chat_template_kwargs": {"reasoning_effort": effort}}
    if not effective_thinking:
        return {"chat_template_kwargs": {"enable_thinking": False}}
    if thinking is True:
        return {"chat_template_kwargs": {"enable_thinking": True}}
    if not model.get("supports_reasoning_effort", True):
        return {"chat_template_kwargs": {"enable_thinking": True}}
    effort = resolve_reasoning_effort(cfg)
    if effort:
        return {"reasoning_effort": effort} if top_level else {"chat_template_kwargs": {"reasoning_effort": effort}}
    return {}


class ThinkStreamParser:
    """Stream parser separating reasoning from content across <think> or [THINK] tags."""

    _TAG_PAIRS = (("<think>", "</think>"), ("[THINK]", "[/THINK]"))

    def __init__(self, on_text: Callable[[str], None] | None = None,
                 on_reasoning: Callable[[str], None] | None = None) -> None:
        self.on_text = on_text
        self.on_reasoning = on_reasoning
        self.in_think = False
        self._close_tag = "</think>"
        self.buffer = ""

    def feed(self, chunk: str) -> tuple[list[str], list[str]]:
        """Processes a chunk of delta.content and returns (text_parts, reasoning_parts)."""
        text_out: list[str] = []
        reasoning_out: list[str] = []
        self.buffer += chunk

        while self.buffer:
            if not self.in_think:
                best_idx = -1
                best_pair = None
                for open_tag, close_tag in self._TAG_PAIRS:
                    idx = self.buffer.find(open_tag)
                    if idx != -1 and (best_idx == -1 or idx < best_idx):
                        best_idx = idx
                        best_pair = (open_tag, close_tag)
                if best_pair is not None:
                    open_tag, close_tag = best_pair
                    before = self.buffer[:best_idx]
                    if before:
                        text_out.append(before)
                        if self.on_text:
                            self.on_text(before)
                    self.in_think = True
                    self._close_tag = close_tag
                    self.buffer = self.buffer[best_idx + len(open_tag):].lstrip("\r\n")
                    continue

                hold = 0
                for open_tag, _ in self._TAG_PAIRS:
                    for i in range(1, min(len(open_tag), len(self.buffer) + 1)):
                        if open_tag.startswith(self.buffer[-i:]):
                            hold = max(hold, i)
                if hold:
                    safe = self.buffer[:-hold]
                    if safe:
                        text_out.append(safe)
                        if self.on_text:
                            self.on_text(safe)
                    self.buffer = self.buffer[-hold:]
                    break
                text_out.append(self.buffer)
                if self.on_text:
                    self.on_text(self.buffer)
                self.buffer = ""
            else:
                close_tag = self._close_tag
                end_idx = self.buffer.find(close_tag)
                if end_idx != -1:
                    thought = self.buffer[:end_idx]
                    if thought:
                        reasoning_out.append(thought)
                        if self.on_reasoning:
                            self.on_reasoning(thought)
                    self.in_think = False
                    self.buffer = self.buffer[end_idx + len(close_tag):].lstrip("\r\n")
                    continue

                matched = False
                for i in range(1, min(len(close_tag), len(self.buffer) + 1)):
                    if close_tag.startswith(self.buffer[-i:]):
                        safe = self.buffer[:-i]
                        if safe:
                            reasoning_out.append(safe)
                            if self.on_reasoning:
                                self.on_reasoning(safe)
                        self.buffer = self.buffer[-i:]
                        matched = True
                        break
                if matched:
                    break
                reasoning_out.append(self.buffer)
                if self.on_reasoning:
                    self.on_reasoning(self.buffer)
                self.buffer = ""
        return text_out, reasoning_out

    def flush(self) -> tuple[list[str], list[str]]:
        """Flush any remaining buffered text at end of stream."""
        text_out: list[str] = []
        reasoning_out: list[str] = []
        if self.buffer:
            if self.in_think:
                reasoning_out.append(self.buffer)
                if self.on_reasoning:
                    self.on_reasoning(self.buffer)
            else:
                text_out.append(self.buffer)
                if self.on_text:
                    self.on_text(self.buffer)
            self.buffer = ""
        return text_out, reasoning_out


class LLMClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        import httpx
        # The read timeout bounds gaps between bytes; large prompts can take over 80 seconds.
        # A stalled stream therefore fails sooner than the old 600-second overall timeout.
        self.client = OpenAI(
            base_url=cfg.base_url + "/v1", api_key="local",
            max_retries=0,
            timeout=httpx.Timeout(connect=10.0, read=float(cfg.model().get("read_timeout", 300)),
                                  write=30.0, pool=30.0),
        )
        self.model_name = "local-model"  # llama-server accepts any API key
        self.on_prompt_progress = None
        self.on_generation_started = None

    # ------------------------------------------------------------------
    def stream(self, messages: list[dict], tools: list[dict] | None = None,
               sampling: dict | None = None,
               thinking: bool | None = None,
               on_text: Callable[[str], None] | None = None,
               on_reasoning: Callable[[str], None] | None = None,
               on_tool_delta: Callable[[str, str], None] | None = None,
               on_prompt_progress: Callable[[dict], None] | None = None,
               should_stop: Callable[[], bool] | None = None,
               may_abort_prefill: Callable[[], bool] | None = None) -> AssistantResult:
        """Stream a model response and return the assembled text and tool calls."""
        on_prompt_progress = on_prompt_progress or getattr(self, "on_prompt_progress", None)
        s = dict(sampling or self.cfg.sampling(thinking))
        extra_body = _template_kwargs(self.cfg, thinking=thinking)
        if on_prompt_progress:
            extra_body["return_progress"] = True
        if "top_k" in s:
            top_k = s.pop("top_k")
            if top_k is not None:
                extra_body["top_k"] = top_k
        if "min_p" in s:  # Pass min_p through extra_body for llama-server; it is not an SDK parameter
            min_p = s.pop("min_p")
            if min_p is not None:
                extra_body["min_p"] = min_p
        params: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            **_backend_fields(self.cfg),
            **s,
        }
        if tools:
            params["tools"] = tools
        if extra_body:
            params["extra_body"] = extra_body

        res = AssistantResult()
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        tc_acc: dict[int, dict] = {}
        stop_started = None
        generation_started = False
        parser = ThinkStreamParser(on_text=on_text, on_reasoning=on_reasoning)
        model_spec = self.cfg.model()
        effective_effort = (
            ("low" if model_spec.get("always_thinking") else None)
            if thinking is False
            else resolve_reasoning_effort(self.cfg)
        )
        reasoning_guard = ReasoningLoopGuard.for_effort(effective_effort, model=model_spec)
        if should_stop and should_stop():
            res.stopped = True
            return res
        inbox = queue.Queue(maxsize=32)
        cancelled = threading.Event()
        generating = threading.Event()
        stream_box = {}

        def publish(kind, value):
            while not cancelled.is_set():
                try:
                    inbox.put((kind, value), timeout=0.1)
                    return
                except queue.Full:
                    pass

        def receive():
            try:
                stream = self.client.chat.completions.create(**params)
                stream_box["stream"] = stream
                if not cancelled.is_set():
                    for chunk in stream:
                        if cancelled.is_set():
                            break
                        publish("chunk", chunk)
                publish("done", None)
            except Exception as exc:
                publish("error", exc)
            finally:
                close = getattr(stream_box.get("stream"), "close", None)
                if callable(close):
                    close()

        def poll_prefill():
            # Strata streams no prompt progress; its monitor data has it while the
            # prompt is read, so the reading indicator looks the same on both engines.
            from harness.strata_backend import prompt_progress
            while not cancelled.wait(1.0) and not generating.is_set():
                progress = prompt_progress(self.cfg)
                if progress and not generating.is_set():
                    publish("progress", progress)

        worker = threading.Thread(target=receive, name="llm-transport", daemon=True)
        worker.start()
        if on_prompt_progress and _backend(self.cfg) == "strata":
            threading.Thread(target=poll_prefill, name="llm-prefill-progress", daemon=True).start()
        last_chunk_at = time.monotonic()
        last_probe_at = 0.0
        idle_probes = 0
        try:
            while True:
                if should_stop and should_stop():
                    # Interrupting while the prompt is still being read discards the
                    # cached prefix, and the next request pays for all of it again -
                    # measured at a quarter of an hour on a 109k context. A
                    # clarification can wait for the prefill; a stop cannot.
                    if (generation_started or may_abort_prefill is None
                            or may_abort_prefill()):
                        stop_started = stop_started or time.monotonic()
                        visible = "".join(text_parts)
                        if (not visible or parser.in_think or tc_acc
                                or SENTENCE_END_RE.search(visible)
                                or time.monotonic() - stop_started >= 0.75):
                            res.stopped = True
                            break
                now = time.monotonic()
                if now - last_chunk_at > 90 and now - last_probe_at > 10:
                    from harness.servermgmt import slots_processing
                    last_probe_at = now
                    idle_probes = idle_probes + 1 if slots_processing(self.cfg) is False else 0
                    if idle_probes >= 2:
                        raise RuntimeError("Model connection stalled: the server is idle and no output arrived")
                try:
                    kind, chunk = inbox.get(timeout=0.05)
                except queue.Empty:
                    continue
                if kind == "done":
                    res.stopped = stop_started is not None
                    break
                if kind == "progress":
                    last_chunk_at = time.monotonic()
                    idle_probes = 0
                    if on_prompt_progress and not generation_started:
                        on_prompt_progress(chunk)
                    continue
                if kind == "error":
                    from harness.servermgmt import last_failure, record_allocation_failure
                    record_allocation_failure(self.cfg, chunk)
                    failure = last_failure(self.cfg)
                    if failure.get("model") == self.cfg.model_key() and failure.get("error"):
                        raise RuntimeError(failure["error"]) from chunk
                    raise chunk
                last_chunk_at = time.monotonic()
                idle_probes = 0
                progress = getattr(chunk, "prompt_progress", None)
                if isinstance(progress, dict) and on_prompt_progress:
                    on_prompt_progress(progress)
                timings = getattr(chunk, "timings", None)
                usage = getattr(chunk, "usage", None)
                if usage:
                    res.usage = usage.model_dump() if hasattr(usage, "model_dump") else dict(usage)
                if isinstance(timings, dict):
                    res.usage["timings"] = timings
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta is None:
                    continue
                # llama.cpp returns reasoning_content, or reasoning in some versions.
                r = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                if not generation_started and (r or delta.content or delta.tool_calls):
                    generation_started = True
                    generating.set()
                    generation_callback = getattr(self, "on_generation_started", None)
                    if generation_callback:
                        generation_callback()
                if r:
                    reasoning_parts.append(r)
                    if on_reasoning:
                        on_reasoning(r)
                    if reasoning_guard.feed(r):
                        res.reasoning_loop_detected = True
                        res.reasoning_loop_reason = reasoning_guard.reason
                        break
                if delta.content:
                    tp, rp = parser.feed(delta.content)
                    if tp:
                        text_parts.extend(tp)
                    if rp:
                        reasoning_parts.extend(rp)
                        if reasoning_guard.feed("".join(rp)):
                            res.reasoning_loop_detected = True
                            res.reasoning_loop_reason = reasoning_guard.reason
                            break
                for tc in delta.tool_calls or []:
                    if tc.index is None:
                        tc.index = 0
                    slot = tc_acc.setdefault(
                        tc.index, {"id": "", "name": "", "arguments": ""})
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            slot["name"] += tc.function.name
                        if tc.function.arguments:
                            slot["arguments"] += tc.function.arguments
                        if on_tool_delta and (tc.function.name or tc.function.arguments):
                            on_tool_delta(tc.function.name or "", tc.function.arguments or "")

            # Flush the parsing buffer at the end of the stream
            ftp, frp = parser.flush()
            if ftp:
                text_parts.extend(ftp)
            if frp:
                reasoning_parts.extend(frp)
        finally:
            cancelled.set()
            close = getattr(stream_box.get("stream"), "close", None)
            if callable(close):
                closer = threading.Thread(target=close, name="llm-close", daemon=True)
                closer.start()
                closer.join(timeout=0.2)
            worker.join(timeout=0.2)

        res.content = "".join(text_parts)
        res.reasoning = "".join(reasoning_parts)
        res.tool_calls = [] if res.stopped else [
            {
                "id": slot["id"] or f"call_{i}",
                "type": "function",
                "function": {"name": slot["name"], "arguments": slot["arguments"]},
            }
            for i, slot in sorted(tc_acc.items())
        ]
        self.last_usage = res.usage
        return res

    # ------------------------------------------------------------------
    def ask(self, messages: list[dict], tools: list[dict] | None = None,
            sampling: dict | None = None,
            thinking: bool | None = None) -> AssistantResult:
        """Make a non-streaming call for short requests.

        thinking=None follows configuration; False explicitly disables thinking for operations such as summarization."""
        s = dict(sampling or self.cfg.sampling(thinking))
        extra_body: dict[str, Any] = _template_kwargs(self.cfg, thinking=thinking)
        if "top_k" in s:
            top_k = s.pop("top_k")
            if top_k is not None:
                extra_body["top_k"] = top_k
        if "min_p" in s:  # Pass min_p through extra_body for llama-server; it is not an SDK parameter
            min_p = s.pop("min_p")
            if min_p is not None:
                extra_body["min_p"] = min_p
        params: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            **_backend_fields(self.cfg),
            **s,
        }
        if tools:
            params["tools"] = tools
        if extra_body:
            params["extra_body"] = extra_body
        resp = self.client.chat.completions.create(**params)
        msg = resp.choices[0].message
        raw_content = msg.content or ""
        r = getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None) or ""
        for think_re in (r"<think>(.*?)</think>", r"\[THINK\](.*?)\[/THINK\]"):
            think_match = re.search(think_re, raw_content, re.DOTALL)
            if think_match:
                extracted_thought = think_match.group(1).strip()
                if not r:
                    r = extracted_thought
                raw_content = re.sub(think_re, "", raw_content, flags=re.DOTALL).lstrip("\r\n")
                break
        res = AssistantResult(content=raw_content, reasoning=r)
        for tc in msg.tool_calls or []:
            res.tool_calls.append({
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"},
            })
        return res

    # ------------------------------------------------------------------
    def health(self) -> bool:
        try:
            self.client.models.list()
            return True
        except Exception:
            return False


def parse_tool_arguments(raw: str) -> dict:
    """Parse tool arguments defensively because model-generated JSON may be malformed."""
    if not raw or not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: locate the first JSON object block.
        start, end = raw.find("{"), raw.rfind("}")
        if 0 <= start < end:
            try:
                return json.loads(raw[start:end + 1])
            except json.JSONDecodeError:
                pass
        raise ValueError(f"Could not parse tool-call arguments: {raw[:200]!r}")
