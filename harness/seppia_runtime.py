"""Prepare the Seppia engine and companion Qwen4 artifacts inside Marvin.

Seppia ships as a pinned Windows x64 CUDA 13.4 archive (`seppia-windows-x86_64-cu134.zip`,
zero Python runtime). Thanks to CUDA 13 Minor Version Compatibility it runs on any NVIDIA
driver supporting CUDA 13.0+ (R580+) and reuses Marvin's existing `runtime/llama/` CUDA 13
DLLs (`cublasLt64_13.dll`, `cudart64_13.dll`) whenever present — avoiding 471 MB of
duplicate DLLs on disk, while falling back to extracting the bundled DLLs if `runtime/llama/`
is not yet installed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

from harness import seppia_backend
from harness.config import ROOT, Config
from harness.runtime_update import activate_runtime, sha256

VERSION = "0.8.2"
RELEASE_TAG = f"v{VERSION}"
CUDA_VARIANT = "cu134"
ENGINE = {
    "url": f"https://github.com/sfumato-ai/seppia/releases/download/{RELEASE_TAG}/seppia-windows-x86_64-{CUDA_VARIANT}.zip",
    "name": f"seppia-windows-x86_64-{CUDA_VARIANT}.zip",
    "sha256": "2ff57e4ec14b6fbf325f3ea855e8d1b85c56a570aa71e2813d0c89f3d2747ad3",
}
# The Full installer's offline copy of the pinned release archive (scripts/build_full_payload.py).
BUNDLED = ROOT / "runtime" / "seppia-offline"
MARKER = ".marvin-seppia.json"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_CUDA13_DLL_NAMES = {name.lower() for name in seppia_backend.CUDA13_REQUIRED_DLLS}


def _check(path: Path, spec: dict) -> bool:
    try:
        return sha256(path) == spec["sha256"]
    except OSError:
        return False


def _fetch(spec: dict, cache: Path, *, cancelled=None, progress=print) -> Path:
    import requests
    path = cache / spec["name"]
    if path.is_file() and _check(path, spec):
        return path
    bundled = BUNDLED / spec["name"]
    if bundled.is_file() and _check(bundled, spec):
        return bundled
    progress(f"Downloading {spec['url']}")
    partial = path.with_name(path.name + ".part")
    with requests.get(spec["url"], stream=True, timeout=(15, 60)) as response, partial.open("wb") as output:
        response.raise_for_status()
        for chunk in response.iter_content(4 * 1024**2):
            if cancelled and cancelled():
                raise InterruptedError("Model preparation cancelled")
            output.write(chunk)
    if not _check(partial, spec):
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"The download of {spec['url']} does not match its pinned checksum.")
    partial.replace(path)
    return path


def _extract_seppia(archive_path: Path, target: Path, *, skip_shared_cuda: bool = False) -> None:
    """Extract Seppia binary (flattening bin/) and legal notices safely into `target`.

    When `skip_shared_cuda` is True, omits the bundled CUDA 13 DLLs that Marvin already
    provides under `runtime/llama/`.
    """
    target_resolved = target.resolve()
    entries: list[tuple[zipfile.ZipInfo, Path]] = []
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            raw = info.filename.replace("\\", "/").lstrip("/")
            if not raw:
                continue
            parts = [p for p in raw.split("/") if p]
            if not parts or any(p == ".." for p in parts):
                raise ValueError(f"Unexpected path in {archive_path.name}: {info.filename}")
            # Release zip places executables/DLLs inside bin/ and notices at the root.
            if parts[0].lower() == "bin" and len(parts) >= 2:
                rel_parts = parts[1:]
            else:
                rel_parts = parts
            filename = rel_parts[-1]
            if skip_shared_cuda and filename.lower() in _CUDA13_DLL_NAMES:
                continue
            destination = (target_resolved / Path(*rel_parts)).resolve()
            if not destination.is_relative_to(target_resolved):
                raise ValueError(f"Unexpected path in {archive_path.name}: {info.filename}")
            entries.append((info, destination))
        for info, destination in entries:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, destination.open("wb") as output:
                shutil.copyfileobj(source, output)


def validate_runtime(stage: Path, cfg: Config) -> None:
    """Confirm the unpacked Seppia binary exists and runs cleanly with resolved CUDA 13 DLLs."""
    exe = stage / ("seppia.exe" if seppia_backend.WINDOWS else "seppia")
    if not exe.is_file():
        raise RuntimeError(f"seppia binary missing after extraction: {exe}")
    env = seppia_backend.server_env(cfg, extra_dirs=[str(stage)])
    result = subprocess.run(
        [str(exe), "--help"],
        cwd=str(stage),
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        creationflags=NO_WINDOW,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-300:]
        raise RuntimeError(f"Seppia runtime validation failed (exit code {result.returncode}): {detail}")


def installed_record(cfg: Config) -> dict:
    try:
        return json.loads((seppia_backend.program_dir(cfg) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def runtime_current(cfg: Config, key: str) -> bool:
    """Whether the Seppia program folder is ready and at the pinned version."""
    if seppia_backend.runtime_problems(cfg, key):
        return False
    record = installed_record(cfg)
    return not record or (record.get("version") == VERSION and record.get("cuda_variant", CUDA_VARIANT) == CUDA_VARIANT)


def install(cfg: Config, *, cancelled=None, progress=print, on_phase=None) -> Path:
    """Download/unpack the pinned Seppia release, validate it, and swap it in atomically."""
    target = seppia_backend.program_dir(cfg)
    runtime = cfg.path("paths.runtime_dir")
    cache = runtime / "runtime-archives" / f"seppia-{VERSION}-{CUDA_VARIANT}"
    cache.mkdir(parents=True, exist_ok=True)
    if on_phase:
        on_phase("downloading")
    archive = _fetch(ENGINE, cache, cancelled=cancelled, progress=progress)
    if on_phase:
        on_phase("preparing")
    stage = runtime / "seppia-candidates" / f"{VERSION}-{time.time_ns()}"
    stage.mkdir(parents=True)
    try:
        progress(f"Preparing Seppia {VERSION} ({CUDA_VARIANT})")
        skip_cuda = seppia_backend.shared_llama_cuda_dir(cfg) is not None
        _extract_seppia(archive, stage, skip_shared_cuda=skip_cuda)
        validate_runtime(stage, cfg)
        (stage / MARKER).write_text(json.dumps({
            "version": VERSION,
            "release": RELEASE_TAG,
            "cuda_variant": CUDA_VARIANT,
            "shared_llama_cuda": skip_cuda,
            "engine": ENGINE["sha256"],
            "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, indent=2), encoding="utf-8")
        if cancelled and cancelled():
            raise InterruptedError("Model preparation cancelled")
        target.parent.mkdir(parents=True, exist_ok=True)
        backup = activate_runtime(stage, target)
        if backup:
            progress(f"Previous Seppia runtime preserved at {backup}")
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return target


def ensure_runtime(cfg: Config, key: str, *, cancelled=None, progress=print, on_phase=None) -> None:
    if not runtime_current(cfg, key):
        install(cfg, cancelled=cancelled, progress=progress, on_phase=on_phase)


def prepare_model(cfg: Config, key: str, *, cancelled=None, progress=print,
                  on_phase=None, on_download_progress=None) -> None:
    """Ensure any companion Seppia artifacts (such as Qwen4's DFlash2 drafter) are present."""
    catalog_name = seppia_backend.settings(cfg, key).get("dflash2_catalog")
    if not catalog_name:
        return
    from harness import model_catalog
    from harness.model_files import download_pinned_model, model_ready
    spec = getattr(model_catalog, catalog_name, None)
    if not isinstance(spec, dict):
        return
    root = cfg.model_root(key)
    if model_ready(root, spec):
        return
    if on_phase:
        on_phase("downloading")
    progress(f"Downloading {spec.get('alias', catalog_name)}")
    download_pinned_model(
        root,
        spec,
        should_stop=cancelled,
        on_progress=on_download_progress,
        on_phase=on_phase,
    )
