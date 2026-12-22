"""Prepare the Strata engine and a Flash-Next model's derived files inside Marvin.

Design: docs/design/2026-10-05-strata-backend.md, section 2.7. Everything runs in
the usual download, verify and prepare phases of a model switch, so the user sees
only the model's progress:

- the engine (`ensure_runtime`): Strata's pinned source (its server and tools),
  the release engine, llama.cpp's gguf-py for the packer and a private Python
  environment from a hashed lock, staged under runtime/strata-candidates,
  checked, and swapped in like the llama.cpp runtime (harness/runtime_update.py);
- a model's derived files (`prepare_model`), once its weights are verified: the
  pack Strata reads the GGUF through, and the MTP draft layer built from the
  pinned upstream checkpoint. Each step can be repeated after an interruption.

A folder that already holds a working Strata (one Strata's own setup prepared,
named in paths.strata_dir) is used as it is.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile

from harness import strata_backend
from harness.config import ROOT, Config
from harness.runtime_update import activate_runtime, extract_archive, sha256

VERSION = "0.2.17"
ENGINE_VERSION = "0.1.63"
# Strata v0.2.17 moved the terminal server/tools/data under terminal/; GitHub's
# generated archives are checked by their content, the release asset by its bytes.
SOURCE = {"url": "https://github.com/Niko1221/Strata/archive/12d491da4a6904eb49aaa6f2f63ec4b1a17582e3.zip",
          "name": "strata-source.zip", "subtree": "terminal/", "strip_subtree": True,
          "content": "9db78acc13864588cb295a929e891b47533a5accb75944e71b5266df6a4ff32a"}
ENGINE = {"url": f"https://github.com/Niko1221/Strata/releases/download/v{VERSION}/strata-engine-{ENGINE_VERSION}-windows-x86_64-cuda-cuda13.tar.gz",
          "name": f"strata-engine-{ENGINE_VERSION}-windows-x86_64-cuda-cuda13.tar.gz",
          "sha256": "fc9864851a3f76855f25ba5f5ff1eb42d46c3c6ed45c22534dc9910f20d9dc0f"}
# The packer reads the GGUF with llama.cpp's gguf-py at the commit Strata's setup pins.
GGUF_PY = {"url": "https://github.com/ggml-org/llama.cpp/archive/3cf03257f219afbe7334045ff7c6a06ac68c627d.zip",
           "name": "llama.cpp-gguf-py.zip", "subtree": "gguf-py/",
           "content": "96c1f2d0a346feba623eeb26b3d4e5a290d28aa4850dad121208517b0861c42f"}
LOCK = ROOT / "requirements-strata-py312.lock"
# The Full installer's copy of the downloads and the packages as wheels
# (scripts/build_full_payload.py), so the engine is prepared without the internet.
BUNDLED = ROOT / "runtime" / "strata-offline"
MARKER = ".marvin-strata.json"
DRAFT_VOCAB = "draft_vocab.bin"      # Strata setup's default subset for the draft head

# PolyStrata (simplexai-labs/PolyStrata) serves Qwen4-35B-A3B natively with
# DFlash2 and --vram-pool alongside classic Strata v0.2.17 (Flash-Next).
POLY_VERSION = "0.2.20-poly.12"
POLY_ENGINE_VERSION = "0.1.66"
POLY_SOURCE = {
    "url": f"https://github.com/simplexai-labs/PolyStrata/archive/refs/tags/v{POLY_VERSION}.zip",
    "name": "polystrata-source.zip", "subtree": "terminal/", "strip_subtree": True,
    "content": "1463e6223839d542a12a4e7ad683efd3dd697694d075a1826a2c2d82f22fcb13",
}
POLY_ENGINE = {
    "url": f"https://github.com/simplexai-labs/PolyStrata/releases/download/v{POLY_VERSION}/strata-poly-windows-x64-7c16e2d38bef8f3b.zip",
    "name": "strata-poly-windows-x64-7c16e2d38bef8f3b.zip",
    "sha256": "6d48242b2ca251f280530652bbd434c41aba64530e72db07faa653bbf57d762c",
}
POLY_BUNDLED = ROOT / "runtime" / "polystrata-offline"
POLY_MARKER = ".marvin-polystrata.json"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SHARED_CUDA13_DLLS = frozenset({"cublas64_13.dll", "cublaslt64_13.dll", "cudart64_13.dll"})


def _content_digest(archive: zipfile.ZipFile, subtree: str = "") -> str:
    """SHA-256 over the files' own hashes, independent of how the archive was compressed."""
    items = []
    for info in archive.infolist():
        if info.is_dir():
            continue
        relative = info.filename.split("/", 1)[1] if "/" in info.filename else info.filename
        if relative.startswith(subtree):
            items.append(f"{relative}\0{hashlib.sha256(archive.read(info)).hexdigest()}\n")
    return hashlib.sha256("".join(sorted(items)).encode()).hexdigest()


def _check(path: Path, spec: dict) -> bool:
    try:
        if "sha256" in spec:
            return sha256(path) == spec["sha256"]
        with zipfile.ZipFile(path) as archive:
            return _content_digest(archive, spec.get("subtree", "")) == spec["content"]
    except (OSError, zipfile.BadZipFile):
        return False


def _fetch(spec: dict, cache: Path, *, bundled_dir: Path | None = None, cancelled=None, progress=print) -> Path:
    import requests
    path = cache / spec["name"]
    if path.is_file() and _check(path, spec):
        return path
    bundled = (bundled_dir or BUNDLED) / spec["name"]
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


def _extract_stripped(archive_path: Path, target: Path, subtree: str = "", *, strip_subtree: bool = False) -> None:
    """Extract the archive's single top folder (or only `subtree` of it) into `target`."""
    with zipfile.ZipFile(archive_path) as archive:
        tops = {info.filename.split("/", 1)[0] for info in archive.infolist() if "/" in info.filename}
        single = len(tops) == 1 and all("/" in info.filename for info in archive.infolist())
        for info in archive.infolist():
            name = info.filename.split("/", 1)[1] if single else info.filename
            if not name or (subtree and not name.startswith(subtree)):
                continue
            if subtree and strip_subtree:
                name = name[len(subtree):]
                if not name:
                    continue
            destination = (target / name).resolve()
            if not destination.is_relative_to(target.resolve()):
                raise ValueError(f"Unexpected path in {archive_path.name}: {info.filename}")
            if info.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, destination.open("wb") as output:
                shutil.copyfileobj(source, output)


def _extract_engine(archive_path: Path, target: Path, *, skip_shared_cuda: bool = False) -> None:
    """Extract the prebuilt engine archive (.tar.gz or .zip), rejecting unsafe paths and links.

    When `skip_shared_cuda` is True, omits the bundled CUDA 13 cuBLAS/cudart DLLs that
    Marvin already ships under `runtime/llama/`.
    """
    target = target.resolve()
    if archive_path.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:gz") as archive:
            members = archive.getmembers()
            for member in members:
                if member.issym() or member.islnk() or member.isdev():
                    raise ValueError(f"Unsafe link/device in {archive_path.name}: {member.name}")
                destination = (target / member.name).resolve()
                if not destination.is_relative_to(target):
                    raise ValueError(f"Unsafe path in {archive_path.name}: {member.name}")
            for member in members:
                destination = (target / member.name).resolve()
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    if skip_shared_cuda and destination.name.lower() in SHARED_CUDA13_DLLS:
                        continue
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    src = archive.extractfile(member)
                    if src is not None:
                        with src, destination.open("wb") as out:
                            shutil.copyfileobj(src, out)
    else:
        extract_archive(archive_path, target)


def _has_shared_llama_cuda13(cfg: Config) -> bool:
    pattern = "cublas64_13.dll" if os.name == "nt" else "libcublas.so.13*"
    llama_exe = cfg.llama_server_exe()
    if llama_exe is not None and any(llama_exe.parent.glob(pattern)):
        return True
    llama_dir = cfg.path("paths.llama_dir")
    return llama_dir.is_dir() and any(llama_dir.rglob(pattern))


def _bundled_engine_dir(bundled_dir: Path | None = None) -> Path | None:
    """Return the Full installer's unpacked deduplicated Strata engine directory when intact."""
    engine_dir = (bundled_dir or BUNDLED) / "engine"
    manifest_path = engine_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (manifest.get("engine_version") != ENGINE_VERSION
                or manifest.get("archive_sha256") != ENGINE["sha256"]):
            return None
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            return None
        resolved_dir = engine_dir.resolve()
        for rel, expected in files.items():
            candidate = (resolved_dir / rel).resolve()
            if not candidate.is_relative_to(resolved_dir) or not candidate.is_file():
                return None
            if sha256(candidate) != expected:
                return None
    except (OSError, ValueError, TypeError):
        return None
    return engine_dir


def _base_python() -> Path:
    """The interpreter Marvin's own environment was made from (runtime/python in Full)."""
    bundled = ROOT / "runtime" / "python" / "python.exe"
    if bundled.is_file():
        return bundled
    return Path(getattr(sys, "_base_executable", None) or sys.executable)


def _run(argv: list, *, cwd: Path, env: dict | None = None, cancelled=None, progress=print, what: str) -> None:
    """Run one preparation step, passing its output on; a failure says what failed and how it ended."""
    tail: list[str] = []
    proc = subprocess.Popen([str(a) for a in argv], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=NO_WINDOW)
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                tail = (tail + [line])[-12:]
                progress(f"    {line}")
            if cancelled and cancelled():
                proc.terminate()
                raise InterruptedError("Model preparation cancelled")
        code = proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if code:
        raise RuntimeError(f"{what} failed (exit code {code}): " + " | ".join(tail[-4:]))


def tool_env(cfg: Config, key: str | None = None) -> dict:
    env = strata_backend.server_env()
    env["STRATA_GGUF_PY"] = str(strata_backend.program_dir(cfg, key) / "third_party" / "llama.cpp" / "gguf-py")
    return env


def _lock_digest() -> str:
    return sha256(LOCK)


def installed_record(cfg: Config, key: str | None = None) -> dict:
    marker = POLY_MARKER if strata_backend.is_poly(cfg, key) else MARKER
    try:
        return json.loads((strata_backend.program_dir(cfg, key) / marker).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def runtime_current(cfg: Config, key: str) -> bool:
    """Whether the program folder can start the model: every file present, and, where Marvin
    installed it, the pinned version. A folder Strata's setup prepared has no record and is kept."""
    if strata_backend.runtime_problems(cfg, key):
        return False
    record = installed_record(cfg, key)
    expected = POLY_VERSION if strata_backend.is_poly(cfg, key) else VERSION
    return not record or (record.get("version") == expected and record.get("lock") == _lock_digest())


def install(cfg: Config, *, cancelled=None, progress=print, on_phase=None) -> Path:
    """Stage the pinned engine, server, tools and Python environment, check them and swap them in."""
    target = strata_backend.program_dir(cfg)
    runtime = cfg.path("paths.runtime_dir")
    cache = runtime / "runtime-archives" / f"strata-{VERSION}"
    cache.mkdir(parents=True, exist_ok=True)
    if on_phase:
        on_phase("downloading")
    shared_cuda = _has_shared_llama_cuda13(cfg)
    bundled_engine = _bundled_engine_dir() if shared_cuda else None
    archives = {
        "source": _fetch(SOURCE, cache, cancelled=cancelled, progress=progress),
        "gguf_py": _fetch(GGUF_PY, cache, cancelled=cancelled, progress=progress),
    }
    if bundled_engine is None:
        archives["engine"] = _fetch(ENGINE, cache, cancelled=cancelled, progress=progress)
    if on_phase:
        on_phase("preparing")
    stage = runtime / "strata-candidates" / f"{VERSION}-{time.time_ns()}"
    stage.mkdir(parents=True)
    try:
        progress(f"Preparing the model engine {VERSION}")
        _extract_stripped(archives["source"], stage, SOURCE.get("subtree", ""),
                          strip_subtree=bool(SOURCE.get("strip_subtree")))
        _extract_stripped(archives["gguf_py"], stage / "third_party" / "llama.cpp", GGUF_PY["subtree"])
        (stage / "engine").mkdir(exist_ok=True)
        if bundled_engine is not None:
            manifest = json.loads((bundled_engine / "manifest.json").read_text(encoding="utf-8"))
            for rel in manifest["files"]:
                dest = stage / "engine" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(bundled_engine / rel, dest)
        else:
            _extract_engine(archives["engine"], stage / "engine", skip_shared_cuda=shared_cuda)
        venv_python = stage / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        _run([_base_python(), "-m", "venv", stage / ".venv"], cwd=stage, cancelled=cancelled, progress=progress,
             what="Creating the engine's Python environment")
        wheels = BUNDLED / "wheels"
        offline = ["--no-index", "--find-links", wheels] if any(wheels.glob("*.whl")) else []
        _run([venv_python, "-m", "pip", "install", "--require-hashes", "--no-deps", "--disable-pip-version-check",
              "--no-input", *offline, "-r", LOCK], cwd=stage, cancelled=cancelled, progress=progress,
             what="Installing the engine's Python packages")
        build = json.loads((stage / "engine" / "BUILD.json").read_text(encoding="utf-8"))
        if build.get("version") != ENGINE_VERSION:
            raise RuntimeError(f"The downloaded engine reports version {build.get('version')}, not {ENGINE_VERSION}.")
        cuda_roots = (stage / "engine", cfg.path("paths.llama_dir"), stage / ".venv")
        has_cublas = any(root.is_dir() and any(root.rglob("cublas64_13.dll")) for root in cuda_roots)
        if not has_cublas:
            raise RuntimeError("The engine's CUDA libraries (cublas64_13.dll) were not installed.")
        driver = _driver_version()
        if driver and driver < 580:
            progress(f"[WARNING] The NVIDIA driver is {driver}; the engine needs 580 or newer (CUDA 13).")
        (stage / MARKER).write_text(json.dumps({
            "version": VERSION, "engine_version": ENGINE_VERSION, "source": SOURCE["url"],
            "engine": ENGINE["sha256"], "gguf_py": GGUF_PY["url"],
            "lock": _lock_digest(), "python": str(_base_python()), "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, indent=2), encoding="utf-8")
        if cancelled and cancelled():
            raise InterruptedError("Model preparation cancelled")
        target.parent.mkdir(parents=True, exist_ok=True)
        backup = activate_runtime(stage, target)
        if backup:
            progress(f"Previous model engine preserved at {backup}")
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return target


def _driver_version() -> int | None:
    try:
        output = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                                capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout
        return int(output.strip().splitlines()[0].split(".")[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def _offline_wheels() -> Path | None:
    for folder in (POLY_BUNDLED / "wheels", BUNDLED / "wheels"):
        if folder.is_dir() and any(folder.glob("*.whl")):
            return folder
    return None


def install_poly(cfg: Config, *, cancelled=None, progress=print, on_phase=None) -> Path:
    """Stage the pinned PolyStrata engine, server, tools and Python environment, check and activate them."""
    target = cfg.path("paths.polystrata_dir")
    runtime = cfg.path("paths.runtime_dir")
    cache = runtime / "runtime-archives" / f"polystrata-{POLY_VERSION}"
    cache.mkdir(parents=True, exist_ok=True)
    if on_phase:
        on_phase("downloading")
    archives = {
        "source": _fetch(POLY_SOURCE, cache, bundled_dir=POLY_BUNDLED, cancelled=cancelled, progress=progress),
        "engine": _fetch(POLY_ENGINE, cache, bundled_dir=POLY_BUNDLED, cancelled=cancelled, progress=progress),
    }
    if on_phase:
        on_phase("preparing")
    stage = runtime / "polystrata-candidates" / f"{POLY_VERSION}-{time.time_ns()}"
    stage.mkdir(parents=True)
    try:
        progress(f"Preparing the PolyStrata model engine {POLY_VERSION}")
        _extract_stripped(archives["source"], stage, POLY_SOURCE.get("subtree", ""),
                          strip_subtree=bool(POLY_SOURCE.get("strip_subtree")))
        (stage / "engine-poly").mkdir(exist_ok=True)
        _extract_engine(archives["engine"], stage / "engine-poly")
        venv_python = stage / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        _run([_base_python(), "-m", "venv", stage / ".venv"], cwd=stage, cancelled=cancelled, progress=progress,
             what="Creating the PolyStrata Python environment")
        wheels = _offline_wheels()
        offline = ["--no-index", "--find-links", wheels] if wheels else []
        _run([venv_python, "-m", "pip", "install", "--require-hashes", "--no-deps", "--disable-pip-version-check",
              "--no-input", *offline, "-r", LOCK], cwd=stage, cancelled=cancelled, progress=progress,
             what="Installing the PolyStrata Python packages")
        build = json.loads((stage / "engine-poly" / "BUILD.json").read_text(encoding="utf-8"))
        if build.get("version") != POLY_ENGINE_VERSION:
            raise RuntimeError(
                f"The downloaded PolyStrata engine reports version {build.get('version')}, not {POLY_ENGINE_VERSION}.")
        cuda_roots = (stage / "engine-poly", cfg.path("paths.llama_dir"),
                      cfg.path("paths.strata_dir") / "engine", stage / ".venv")
        has_cublas = any(root.is_dir() and any(root.rglob("cublas64_13.dll")) for root in cuda_roots)
        if not has_cublas:
            raise RuntimeError("CUDA 13 libraries (cublas64_13.dll) were not found in runtime/llama or engine-poly.")
        driver = _driver_version()
        if driver and driver < 580:
            progress(f"[WARNING] The NVIDIA driver is {driver}; the engine needs 580 or newer (CUDA 13).")
        (stage / POLY_MARKER).write_text(json.dumps({
            "version": POLY_VERSION, "engine_version": POLY_ENGINE_VERSION, "source": POLY_SOURCE["url"],
            "engine": POLY_ENGINE["sha256"], "lock": _lock_digest(),
            "python": str(_base_python()), "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, indent=2), encoding="utf-8")
        if cancelled and cancelled():
            raise InterruptedError("Model preparation cancelled")
        target.parent.mkdir(parents=True, exist_ok=True)
        backup = activate_runtime(stage, target)
        if backup:
            progress(f"Previous PolyStrata engine preserved at {backup}")
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return target


def ensure_runtime(cfg: Config, key: str, *, cancelled=None, progress=print, on_phase=None) -> None:
    if not runtime_current(cfg, key):
        if strata_backend.is_poly(cfg, key):
            install_poly(cfg, cancelled=cancelled, progress=progress, on_phase=on_phase)
        else:
            install(cfg, cancelled=cancelled, progress=progress, on_phase=on_phase)


def _mtp_complete(rt: Path) -> bool:
    return all((rt / name).is_file() for name in ("experts.bin", "dense.bin", "dense.txt"))


def prepare_model(cfg: Config, key: str, *, cancelled=None, progress=print, on_phase=None,
                  on_download_progress=None) -> None:
    """Prepare derived files for a Strata or PolyStrata model whose weights are verified."""
    settings = strata_backend.settings(cfg, key)
    program, python, env = strata_backend.program_dir(cfg, key), strata_backend.python_exe(cfg, key), tool_env(cfg, key)
    if strata_backend.is_poly(cfg, key):
        tok = strata_backend.tokenizer_dir(cfg, key)
        if not (tok / "vocab.json").is_file() or not (tok / "chat_template.jinja").is_file():
            if on_phase:
                on_phase("preparing")
            progress(f"Extracting model tokenizer into {tok}")
            tok.parent.mkdir(parents=True, exist_ok=True)
            _run([python, program / "tools" / "strata_tokenizer.py",
                  "--gguf", cfg.model_file(key), "--out", tok.parent],
                 cwd=program, env=env, cancelled=cancelled, progress=progress,
                 what="Extracting the model tokenizer")
        profile = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
        catalog_name = settings.get("dflash2_catalog")
        if catalog_name and str(profile.get("draft") or "dflash2").lower() == "dflash2":
            from harness import model_catalog
            from harness.model_files import download_pinned_model, model_ready
            spec = getattr(model_catalog, str(catalog_name), None)
            if spec and not model_ready(cfg.model_root(key), spec):
                if on_phase:
                    on_phase("downloading")
                progress("Downloading the DFlash2 drafter for faster answers")
                download_pinned_model(cfg.model_root(key), spec, should_stop=cancelled,
                                      on_progress=on_download_progress, on_phase=on_phase)
        return
    data = strata_backend.data_dir(cfg)
    pack = data / settings["pack"]
    if not (pack / "native_experts.txt").is_file() or not (pack / "tokenizer" / "vocab.json").is_file():
        if on_phase:
            on_phase("preparing")
        progress(f"Preparing the model files in {pack}")
        _run([python, program / "tools" / "iq_pack.py", "--gguf", cfg.model_file(key), "--out", pack],
             cwd=program, env=env, cancelled=cancelled, progress=progress, what="Preparing the model files")
    dflash2_rel = settings.get("dflash2")
    dflash2_file = (data / dflash2_rel) if dflash2_rel else None
    strata_cli = program / "strata.py"
    if dflash2_file is not None and dflash2_file.is_file():
        return
    if dflash2_file is not None and strata_cli.is_file():
        if on_phase:
            on_phase("downloading")
        progress("Downloading the DFlash2 drafter for faster answers")
        _run([python, strata_cli, "drafting", "fetch", "--data-dir", str(data),
              "--family", "qwen", "--model", "IQ3_S", "--mode", "dflash2"],
             cwd=program, env=env, cancelled=cancelled, progress=progress,
             what="Downloading the DFlash2 drafter")
        if dflash2_file.is_file():
            return
    rt = data / settings["mtp"]
    mtp = rt.parent
    if not _mtp_complete(rt):
        if on_phase:
            on_phase("downloading")
        progress("Downloading the draft layer for faster answers")
        _run([python, program / "tools" / "mtp_fetch.py", "fetch", "--out", mtp], cwd=program, env=env,
             cancelled=cancelled, progress=progress, what="Downloading the draft layer")
        if on_phase:
            on_phase("preparing")
        gguf = mtp / "mtp-q2_0.gguf"
        _run([python, program / "tools" / "mtp_pack.py", "--src", mtp, "--experts", "q2_0", "--out", gguf],
             cwd=program, env=env, cancelled=cancelled, progress=progress, what="Preparing the draft layer")
        # mtp_rt writes in place; a finished folder only takes the place of the old one.
        partial = mtp / (rt.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        _run([python, program / "tools" / "mtp_rt.py", "--gguf", gguf, "--out", partial], cwd=program, env=env,
             cancelled=cancelled, progress=progress, what="Preparing the draft layer")
        if rt.exists():
            rt.rename(mtp / f"{rt.name}-incomplete-{time.time_ns()}")
        partial.rename(rt)
    vocab = rt / DRAFT_VOCAB
    if not vocab.exists() and (program / "data" / DRAFT_VOCAB).is_file():
        shutil.copyfile(program / "data" / DRAFT_VOCAB, vocab)
