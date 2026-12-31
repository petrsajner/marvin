"""What another local program needs to use the model Marvin runs.

The model itself is reached at its OpenAI-compatible address. Models differ in how
thinking is requested and which sampling suits them, so each thinking level comes
with the request fields that select it: a program merges them into its request and
needs no knowledge of the model or the engine behind it.

This describes the running model; it starts nothing and exposes no Marvin tools."""
from __future__ import annotations

import copy
import json

from harness import servermgmt
from harness.config import Config
from harness.llm import _template_kwargs

SCHEMA = "marvin.assistant/1"
# The levels of a model whose entry lists none; its chat template refuses any other.
DEFAULT_EFFORTS = ("xhigh", "medium", "low")


def thinking_levels(cfg: Config) -> dict[str, dict]:
    """Request fields for every thinking level the configured model offers, deepest first."""
    model = cfg.model()
    levels = {}
    efforts = model.get("reasoning_efforts") or DEFAULT_EFFORTS
    if not model.get("supports_reasoning_effort", True):
        efforts = ("high",)
    for effort in efforts:
        chosen = Config({**cfg.data, "thinking": True, "reasoning_effort": effort}, cfg.root)
        levels[effort] = {**chosen.sampling(True), **_template_kwargs(chosen)}
    if not model.get("always_thinking"):
        plain = Config({**cfg.data, "thinking": False}, cfg.root)
        levels["off"] = {**plain.sampling(False), **_template_kwargs(plain)}
    return levels


def describe(cfg: Config, switch) -> dict:
    """The state of the local model: `switch` is the model controller's snapshot."""
    state = servermgmt.server_state(cfg)
    key = servermgmt.running_model(cfg)
    known = key in cfg.data.get("models", {})
    failure = servermgmt.last_failure(cfg).get("error", "") if state == "down" else ""
    if switch.busy or state == "starting":
        status, error = "loading", ""
    elif state == "running":
        status, error = "ready", ""
    else:
        error = switch.error or failure
        status = "failed" if error else "off"
    out = {"schema": SCHEMA, "status": status, "error": error, "busy": False,
           "base_url": f"{cfg.base_url}/v1", "model": None}
    if status == "ready":
        # None means the engine did not answer in time, which is what a working one does.
        out["busy"] = servermgmt.slots_processing(cfg) is not False
        if known:
            running = Config(copy.copy(cfg.data), cfg.root)
            running.data["default_model"] = key
            model = running.model()
            out["model"] = {"id": "local-model", "name": model.get("status_label") or model["alias"],
                            "context": _running_context(cfg) or running.context_size(key),
                            "vision": running.has_vision(key), "tools": True,
                            "thinking": thinking_levels(running)}
    return out


def _running_context(cfg: Config) -> int:
    """The context the running server was launched with; recovery can lower the profile's."""
    try:
        run = json.loads((cfg.path("paths.runtime_dir") / "model-run.json").read_text(encoding="utf-8"))
        return int(run.get("context") or 0)
    except (OSError, ValueError, AttributeError):
        return 0
