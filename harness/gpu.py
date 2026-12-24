"""Detect GPU memory and select compatible model/context profiles.

Measured profiles use approved GPU classes, with allocation recorded separately.
hardware.vram_gb can constrain capacity but cannot invent additional memory."""
from __future__ import annotations

import subprocess
import time
import math

NO_WINDOW = 0x08000000

_total_cache: dict = {"ts": 0.0, "value": None}


def vram_total_gb() -> float | None:
    """Return the first GPU's memory capacity in GiB, cached for 60 seconds, or None."""
    now = time.time()
    if _total_cache["value"] is not None and now - _total_cache["ts"] < 60:
        return _total_cache["value"]
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
            creationflags=NO_WINDOW,
        ).stdout.strip().splitlines()[0]
        value = round(int(out.strip()) / 1024, 1)
    except Exception:
        value = None
    _total_cache.update(ts=now, value=value)
    return value


def normalize_vram_setting(value):
    if value == "auto":
        return "auto"
    if isinstance(value, bool):
        raise ValueError("GPU memory must be automatic or a positive number of GiB")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("GPU memory must be automatic or a positive number of GiB") from None
    if not math.isfinite(number) or number <= 0:
        raise ValueError("GPU memory must be automatic or a positive number of GiB")
    return number


def effective_vram_gb(cfg) -> float | None:
    """Resolve the configured GPU budget, bounded by the detected card capacity."""
    setting = (cfg.data.get("hardware", {}) or {}).get("vram_gb", "auto")
    detected = vram_total_gb()
    try:
        setting = normalize_vram_setting(setting)
    except ValueError:
        setting = "auto"
    if setting == "auto":
        return detected
    return min(setting, detected) if detected else setting


def profile_min_vram(profile: dict) -> float:
    """Return the profile requirement; unknown requirements use a prohibitive default."""
    try:
        return float(profile.get("min_vram_gb", 1e9))
    except (TypeError, ValueError):
        return 1e9


def installed_ram_gib() -> float:
    import psutil
    return psutil.virtual_memory().total / 1024**3


def model_availability(cfg, model_key: str, *, hardware=None) -> tuple[bool, str | None]:
    """Return (available, reason) for hardware-gated models (Infernix Blackwell-only, Seppia Ampere+).

    Standard llama/strata entries do not require a GPU architecture check and return (True, None)
    without invoking nvidia-smi.
    """
    model = cfg.model(model_key)
    requires = model.get("requires_gpu")
    backend = cfg.backend(model_key)
    if not requires and backend == "infernix":
        requires = "blackwell"
    elif not requires and backend == "seppia":
        requires = "ampere_plus"
    if requires == "blackwell":
        from harness.hardware import detect_hardware, driver_major, is_blackwell
        hw = hardware if hardware is not None else detect_hardware()
        if not is_blackwell(hw):
            return False, "Requires NVIDIA RTX 50-series (Blackwell)"
        drv = driver_major(hw.driver)
        if drv is not None and drv < 580:
            return False, "Requires NVIDIA driver 580 or newer"
    elif requires == "ampere_plus":
        from harness.hardware import detect_hardware, driver_major, is_ampere_or_newer
        hw = hardware if hardware is not None else detect_hardware()
        if hw.compute_cap and not is_ampere_or_newer(hw):
            return False, "Requires NVIDIA RTX 30-series or newer (Ampere+)"
        drv = driver_major(hw.driver)
        if drv is not None and drv < 580:
            return False, "Requires NVIDIA driver 580 or newer"
    return True, None


def fitting_profiles(cfg, model_key: str, vram_gb: float | None) -> dict[str, dict]:
    """Return profiles compatible with a known GPU capacity budget and this PC's RAM class."""
    profiles = cfg.kv_cache_profiles(model_key)
    if any("ram_class" in prof for prof in profiles.values()):
        # Profiles measured per RAM class (Strata keeps the experts in RAM).
        from harness.measured_profiles import ram_class
        machine = ram_class(installed_ram_gib())
        profiles = {key: prof for key, prof in profiles.items() if prof.get("ram_class", machine) == machine}
    if any("min_ram_gb" in prof for prof in profiles.values()):
        # Individual CPU-offload profiles that need sufficient system RAM
        # (Windows reports slightly less than nominal DIMM capacity, matching ram_class).
        ram_gib = installed_ram_gib()
        profiles = {key: prof for key, prof in profiles.items()
                    if not prof.get("min_ram_gb") or ram_gib >= prof["min_ram_gb"] - 2}
    if vram_gb is None:
        return profiles
    from harness.measured_profiles import gpu_class
    return {key: prof for key, prof in profiles.items()
            if (prof["gpu_class"] == gpu_class(vram_gb) if "gpu_class" in prof
                else profile_min_vram(prof) <= vram_gb)}


def offered_profiles(cfg, model_key, vram_gb):
    return fitting_profiles(cfg, model_key, vram_gb)


def best_fit(cfg, vram_gb: float | None) -> tuple[str, str] | None:
    """Choose a model and context profile for the available capacity.

    Prefer the requested model, then its family, followed by other models. Within that priority, prefer the largest compatible context. Return None if no profile fits or capacity is unknown."""
    if vram_gb is None:
        return None
    default_key = cfg.model_key()
    def family(key):
        return cfg.model(key).get("family", "qwen" if key in ("q2", "q3", "q4", "q5") else key)
    related = [k for k in cfg.data["models"] if k != default_key and family(k) == family(default_key)]
    all_ordered = [default_key] + related + [k for k in cfg.data["models"] if k != default_key and k not in related]
    # A model that is not downloaded by default is not chosen by default while a
    # standard model fits. On 12 GB cards no larger quant fits, so fall back to
    # fitting optional llama models (such as Q2) instead of returning None.
    standard = [k for k in all_ordered
                if k == default_key or not cfg.model(k).get("optional_download")]
    optional_fallback = [k for k in all_ordered
                         if k not in standard and cfg.backend(k) == "llama"]

    def pick(candidates):
        best: tuple | None = None  # (order, Q8, full cache, context, plain, has_limit, model, profile)
        for order, key in enumerate(candidates):
            if not model_availability(cfg, key)[0]:
                continue
            for prof_key, prof in fitting_profiles(cfg, key, vram_gb).items():
                candidate = (-order, prof.get("cache_type", prof_key) in ("q8_0", "int8"),
                             # A reduced value cache is an option, never the default:
                             # it costs recall over a long conversation, unmeasurably.
                             not prof.get("value_cache_type"),
                             int(prof.get("ctx_size", 0)),
                             prof.get("speculative") is None, "min_vram_gb" in prof, key, prof_key)
                if best is None or candidate > best:
                    best = candidate
        return (best[6], best[7]) if best is not None else None

    return pick(standard) or pick(optional_fallback)


def fits(cfg, model_key: str, profile_key: str, vram_gb: float | None) -> bool:
    """Check profile compatibility; unknown capacity retains known profiles."""
    if not model_availability(cfg, model_key)[0]:
        return False
    return profile_key in fitting_profiles(cfg, model_key, vram_gb)


def lower_memory_profiles(cfg, model_key=None):
    """Ordered fallback ladder under memory pressure.

    The ladder keeps the model, cache precision and weight placement (GPU class).
    A session that started on a speculative (MTP) profile first drops the draft
    at the same context, then interleaves lower contexts as MTP/plain pairs.
    Plain selections never gain MTP during recovery; ``_recovery_origin_mtp``
    preserves the original intent between the ladder's steps.
    """
    key = model_key or cfg.model_key()
    profiles = cfg.kv_cache_profiles(key)
    current_key = cfg.kv_cache_mode(key)
    current = profiles.get(current_key, {})
    context = cfg.context_size(key)
    precision = current.get("cache_type", current_key)
    group = {name: profile for name, profile in profiles.items()
             if profile.get("cache_type", name) == precision
             and profile.get("gpu_class") == current.get("gpu_class")
             and profile.get("ram_class") == current.get("ram_class")
             and profile.get("weights") == current.get("weights")}
    current_mtp = current.get("speculative") == "mtp"
    keep_mtp = current_mtp or key in cfg.data.get("_recovery_origin_mtp", ())
    ladder: list[str] = []
    if current_mtp:
        twin = next((n for n, p in group.items()
                     if not p.get("speculative") and int(p.get("ctx_size", 0)) == context), None)
        if twin:
            ladder.append(twin)
    for size in sorted({int(p.get("ctx_size", 0)) for p in group.values()
                        if int(p.get("ctx_size", 0)) < context}, reverse=True):
        at_size = [(n, p) for n, p in group.items() if int(p.get("ctx_size", 0)) == size]
        if keep_mtp:
            ladder += [n for n, p in at_size if p.get("speculative")]
        ladder += [n for n, p in at_size if not p.get("speculative")]
    return ladder


def download_keys(cfg, vram_gb: float | None) -> list[str]:
    """Select models with a compatible profile; unknown GPU capacity keeps all candidates."""
    keys = [key for key, model in cfg.data["models"].items()
            if (not model.get("optional_download") or key == cfg.model_key())
            and model_availability(cfg, key)[0]]
    if vram_gb is None:
        return keys
    fitting = [k for k in keys if fitting_profiles(cfg, k, vram_gb)]
    if fitting:
        return fitting
    return [key for key in cfg.data["models"]
            if cfg.backend(key) == "llama"
            and (profiles := fitting_profiles(cfg, key, vram_gb))
            and not all(prof.get("min_ram_gb") for prof in profiles.values())]
