"""Run Qwen4-35B-A3B models on the Seppia C++/CUDA inference engine.

servermgmt dispatches here for any model entry whose `backend` is `"seppia"`.
Seppia is a single-binary C++20/CUDA HTTP server (`seppia.exe`, zero Python)
with native OpenAI Chat Completions, Tree-DFlash2 + Suffix speculative decoding,
zero-copy UVA PLE streaming, elastic CUDA VMM KV growth, and GPU vision
(resident on 24 GB+ GPUs, dynamic on 12-16 GB GPUs). It requires an NVIDIA
RTX 30-series or newer GPU (Ampere+, sm_80+) and driver 580+ (CUDA 13.0+).

Layout:
    paths.seppia_dir   seppia.exe  LICENSE  THIRD_PARTY_NOTICES.txt  [fallback CUDA 13 DLLs]
    paths.models_dir   Qwen4-35B-A3B/UD-IQ4_XS/*.gguf  UD-Q5_K_M/*.gguf  mmproj-BF16.gguf  dflash2/
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path

import requests

from harness.config import Config

WINDOWS = os.name == "nt"
# Allocator / planner refusal markers in Seppia logs, beyond servermgmt's generic set.
MEMORY_MARKERS = (
    "exceeds host pin limit",
    "infeasible",
    "does not fit",
    "not enough vram",
    "out of device memory",
    "failed to allocate",
    "cannot allocate",
    "cudaerrormemoryallocation",
)
LOG_TAIL_BYTES = 65536
CUDA13_REQUIRED_DLLS = ("cublasLt64_13.dll", "cudart64_13.dll") if WINDOWS else ("libcublasLt.so.13", "libcudart.so.13")


def program_dir(cfg: Config) -> Path:
    return cfg.path("paths.seppia_dir")


def server_exe(cfg: Config) -> Path:
    return program_dir(cfg) / ("seppia.exe" if WINDOWS else "seppia")


def server_log(cfg: Config) -> Path:
    return cfg.path("paths.runtime_dir") / "seppia-server.log"


def settings(cfg: Config, key: str) -> dict:
    return cfg.model(key).get("seppia") or {}


def dflash2_dir(cfg: Config, key: str) -> Path | None:
    """Path to the Qwen4 DFlash2 drafter folder when configured and complete on disk."""
    rel = settings(cfg, key).get("dflash2")
    if not rel:
        return None
    profile = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
    if str(profile.get("draft") or "").lower() in ("mtp", "none", "off"):
        return None
    path = cfg.model_root(key) / rel
    return path if (path / "model.safetensors").is_file() and (path / "config.json").is_file() else None


def _has_cuda13_libs(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    if WINDOWS:
        return all((directory / name).is_file() for name in CUDA13_REQUIRED_DLLS)
    return any(directory.glob("libcublasLt.so.13*")) and any(directory.glob("libcudart.so.13*"))


def shared_llama_cuda_dir(cfg: Config) -> Path | None:
    """Folder under runtime/llama carrying shared CUDA 13 libraries, if available."""
    llama_exe = cfg.llama_server_exe()
    if llama_exe is not None and _has_cuda13_libs(llama_exe.parent):
        return llama_exe.parent
    llama_dir = cfg.path("paths.llama_dir")
    if _has_cuda13_libs(llama_dir):
        return llama_dir
    if llama_dir.is_dir():
        pattern = "cublasLt64_13.dll" if WINDOWS else "libcublasLt.so.13*"
        for hit in sorted(llama_dir.rglob(pattern)):
            if _has_cuda13_libs(hit.parent):
                return hit.parent
    return None


def lib_dirs(cfg: Config, *, extra_dirs: list[str] | None = None) -> list[str]:
    """Folders containing CUDA 13 DLLs for seppia.exe (own folder first, then shared runtime/llama)."""
    dirs: list[str] = []
    for raw in (extra_dirs or []):
        if raw and raw not in dirs:
            dirs.append(raw)
    prog = program_dir(cfg)
    if _has_cuda13_libs(prog) and str(prog) not in dirs:
        dirs.append(str(prog))
    shared = shared_llama_cuda_dir(cfg)
    if shared is not None and str(shared) not in dirs:
        dirs.append(str(shared))
    return dirs


def server_env(cfg: Config, *, extra_dirs: list[str] | None = None) -> dict[str, str]:
    """Subprocess environment for seppia.exe with shared CUDA 13 DLL directories on PATH."""
    env = dict(os.environ)
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    # Never inherit an external API key that would lock Marvin's own localhost requests out.
    env.pop("SEPPIA_API_KEY", None)
    env.pop("SEPPIA_ADMIN_API_KEY", None)
    dirs = lib_dirs(cfg, extra_dirs=extra_dirs)
    if dirs:
        path_key = "PATH" if WINDOWS else "LD_LIBRARY_PATH"
        existing = env.get(path_key, "")
        env[path_key] = os.pathsep.join(dirs + ([existing] if existing else []))
    return env


def runtime_problems(cfg: Config, key: str) -> list[str]:
    """What the Seppia program folder lacks for a launch; checked before model downloads."""
    needed: list[tuple[str, Path]] = [("the Seppia engine", server_exe(cfg))]
    problems = [f"{label}: {path}" for label, path in needed if not path.is_file()]
    if not problems and not lib_dirs(cfg):
        problems.append(f"CUDA 13 libraries ({', '.join(CUDA13_REQUIRED_DLLS)}) in {program_dir(cfg)} or {cfg.path('paths.llama_dir')}")
    return problems


def model_problems(cfg: Config, key: str) -> list[str]:
    """What the model folder lacks for a Seppia launch once weights are verified."""
    s = settings(cfg, key)
    profile = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
    needed: list[tuple[str, Path]] = [("the model weights", cfg.model_file(key))]
    draft = str(profile.get("draft") or s.get("drafter", "hybrid")).lower()
    if draft in ("hybrid", "dflash2") and s.get("dflash2") and dflash2_dir(cfg, key) is None:
        needed.append(("the DFlash2 drafter", cfg.model_root(key) / s["dflash2"] / "model.safetensors"))
    return [f"{label}: {path}" for label, path in needed if not path.is_file()]


def explain(cfg: Config, key: str, problems: list[str]) -> str:
    name = cfg.model(key).get("status_label") or cfg.model(key).get("alias") or key
    return (
        f"{name} cannot start: some of its files are missing after preparation: "
        + "; ".join(problems)
        + ". Selecting the model again prepares what is missing."
    )


def _ram_tier(hardware=None) -> int:
    """Resolve the PC's RAM tier (64, 48, or 32) for Seppia's Windows 50% host-pin budget."""
    from harness.measured_profiles import ram_class
    if hardware is not None and getattr(hardware, "ram_total", 0):
        installed_gib = hardware.ram_total / 1024**3
    else:
        from harness.gpu import installed_ram_gib
        installed_gib = installed_ram_gib()
    tier = ram_class(installed_gib)
    return tier if tier >= 32 else 32


def placement(cfg: Config, key: str, hardware=None) -> dict:
    """Resolve Seppia's memory placement (PLE I/O, KV parking, KV growth, vision, VRAM cap).

    During context-lowering recovery, `_recovery_placement` freezes the placement so
    recovery keeps the same model, cache precision, and weight placement while only
    lowering `--ctx`.
    """
    frozen = cfg.data.get("_recovery_placement", {})
    if frozen.get("model") == key:
        return dict(frozen)

    s = settings(cfg, key)
    profile = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
    tier = _ram_tier(hardware)
    overrides = (profile.get("ram_overrides") or {}).get(tier) or {}

    ple_io = str(overrides.get("ple_io") or profile.get("ple_io") or s.get("ple_io", "ram"))
    kv_host_budget = str(overrides.get("kv_host_budget") or profile.get("kv_host_budget") or s.get("kv_host_budget", "2gb"))
    kv_grow = bool(overrides["kv_grow"]) if "kv_grow" in overrides else bool(profile.get("kv_grow", True))
    vision = str(profile.get("vision") or s.get("vision", "resident"))

    # Respect explicit user hardware.vram_gb caps below physical VRAM; leave auto on real cards
    # so Seppia's planner reads exact free VRAM without guessing desktop overhead.
    vram_budget: str | None = None
    vram_setting = (cfg.data.get("hardware", {}) or {}).get("vram_gb", "auto")
    if vram_setting != "auto":
        from harness.gpu import effective_vram_gb, vram_total_gb
        detected = (hardware.vram_total / 1024**3) if (hardware is not None and getattr(hardware, "vram_total", 0)) else vram_total_gb()
        budget = effective_vram_gb(cfg)
        if detected and budget and budget < detected - 0.5:
            vram_budget = str(profile.get("vram_budget") or f"{max(4.0, budget - 2.0):.1f}gb")

    out: dict = {
        "model": key,
        "ram_tier": tier,
        "ple_io": ple_io,
        "kv_host_budget": kv_host_budget,
        "kv_grow": kv_grow,
        "vision": vision,
    }
    if vram_budget:
        out["vram_budget"] = vram_budget
    return out


def server_argv(cfg: Config, key: str, context: int, where: dict | None = None) -> list[str]:
    """Build the command line for `seppia serve`."""
    srv = cfg.data["server"]
    s = settings(cfg, key)
    profile = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
    where = where if where is not None else placement(cfg, key)
    kv_fmt = str(profile.get("cache_type") or s.get("kv_format", "int8"))

    argv = [
        str(server_exe(cfg)),
        "serve",
        str(cfg.model_file(key)),
        "--model-id", str(s.get("model_id", "local-model")),
        "--host", str(srv["host"]),
        "--port", str(srv["port"]),
        "--ctx", str(int(context)),
        "--quant", f"kv={kv_fmt}",
    ]

    draft_mode = str(profile.get("draft") or s.get("drafter", "hybrid")).lower()
    df2 = dflash2_dir(cfg, key)
    if draft_mode in ("hybrid", "dflash2") and df2 is not None:
        argv += ["--drafter", draft_mode, "--drafter-path", str(df2)]
    elif draft_mode in ("mtp", "none", "suffix", "auto"):
        argv += ["--drafter", draft_mode]
    else:
        argv += ["--drafter", "auto"]

    mmproj = cfg.mmproj_file(key)
    vmode = str(where.get("vision") or profile.get("vision") or s.get("vision", "resident")).lower()
    if mmproj is not None and mmproj.is_file() and vmode != "off":
        argv += [
            "--vision", vmode,
            "--vision-path", str(mmproj),
            "--image-max-tokens", str(int(s.get("vision_max_tokens", 1024))),
        ]
    else:
        argv.append("--no-vision")

    if where.get("ple_io"):
        argv += ["--ple-io", str(where["ple_io"])]
    if where.get("kv_host_budget"):
        argv += ["--kv-host-budget", str(where["kv_host_budget"])]
    if where.get("kv_grow") is False:
        argv.append("--no-kv-grow")
    if where.get("vram_budget"):
        argv += ["--vram-budget", str(where["vram_budget"])]

    loop_guard = s.get("thinking_loop_guard", "on")
    if loop_guard is not None:
        argv += ["--thinking-loop-guard", str(loop_guard)]

    argv += [str(a) for a in profile.get("engine_args", [])]
    argv += [str(x) for x in srv.get("extra_args", [])]
    return argv


@dataclass(frozen=True)
class PreparedLaunch:
    argv: list[str]
    cwd: Path
    env: dict[str, str]
    placement: dict
    run: dict = field(default_factory=dict)


def prepare(cfg: Config, key: str, context: int, hardware=None) -> PreparedLaunch:
    """Validate Seppia runtime + model artifacts and return launch parameters for servermgmt."""
    problems = runtime_problems(cfg, key) + model_problems(cfg, key)
    if problems:
        raise RuntimeError(explain(cfg, key, problems))
    where = placement(cfg, key, hardware=hardware)
    return PreparedLaunch(
        argv=server_argv(cfg, key, context, where),
        cwd=program_dir(cfg),
        env=server_env(cfg),
        placement=where,
        run={"backend": "seppia"},
    )


def owns_process(cfg: Config, key: str, proc) -> bool:
    """True when `proc` is the Seppia server Marvin started on its configured port."""
    expected_name = "seppia.exe" if WINDOWS else "seppia"
    try:
        if (proc.name() or "").lower() != expected_name:
            return False
        expected_exe = server_exe(cfg)
        if not expected_exe.exists() or Path(proc.exe()).resolve() != expected_exe.resolve():
            return False
        argv = proc.cmdline()
        port_index = argv.index("--port") if "--port" in argv else -1
        return (
            port_index >= 0
            and port_index + 1 < len(argv)
            and argv[port_index + 1] == str(cfg.data["server"]["port"])
        )
    except Exception:
        return False


def ready(cfg: Config, timeout: float = 3.0) -> bool:
    """True when Seppia reports ready=True on /health."""
    try:
        r = requests.get(f"{cfg.base_url}/health", timeout=timeout)
        if r.status_code != 200:
            return False
        body = r.json()
        return isinstance(body, dict) and bool(body.get("ready", body.get("ok", True)))
    except (requests.RequestException, ValueError):
        return False


def slots_processing(cfg: Config, timeout: float = 3.0) -> bool | None:
    """Check /health `running` and `waiting` counters to see if Seppia is serving a request."""
    try:
        r = requests.get(f"{cfg.base_url}/health", timeout=timeout)
        if r.status_code != 200:
            return None
        body = r.json()
        if not isinstance(body, dict) or ("running" not in body and "waiting" not in body):
            return None
        return int(body.get("running") or 0) > 0 or int(body.get("waiting") or 0) > 0
    except Exception:
        return None


def _tail(path: Path, start: int = 0) -> str:
    try:
        with path.open("rb") as stream:
            size = path.stat().st_size
            stream.seek(max(int(start or 0), size - LOG_TAIL_BYTES))
            return stream.read().decode(errors="replace")
    except OSError:
        return ""


def recent_log_text(cfg: Config, run: dict) -> str:
    return _tail(server_log(cfg), run.get("log_offset", 0))


def start_failure(cfg: Config, run: dict) -> str:
    """Summarize why a Seppia launch failed from the recent log tail."""
    lines = [line.strip() for line in recent_log_text(cfg, run).splitlines() if line.strip()]
    detail = ""
    for line in reversed(lines):
        low = line.lower()
        if any(k in low for k in ("error", "failed", "infeasible", "cannot", "refused", "unsupported", "cuda", "exceeds")):
            detail = line
            break
    if not detail and lines:
        detail = lines[-1]
    if detail:
        return f"Seppia could not start the model: {detail}"
    return f"Seppia could not start the model. Details: {server_log(cfg)}"
