"""Build an app-private CPython and locked package payload from local installations."""
from pathlib import Path
import hashlib
import importlib.metadata as metadata
import json
import os
import shutil
import sys
import tempfile
import time
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent


def bundle_strata(target: Path) -> dict:
    """Flash-Next's engine downloads and its Python packages as wheels, so a Full or offline
    installation prepares the engine without the internet (harness/strata_runtime.py).

    Unpacks the Strata engine binaries into `strata-offline/engine/` omitting the duplicate
    505 MB CUDA 13 cuBLAS DLLs already shipped in `runtime/llama/` so Inno Setup's LZMA2
    compresses strata.exe directly without shipping a second copy of cublasLt64_13.dll.
    """
    import subprocess
    sys.path.insert(0, str(ROOT))
    from harness import strata_runtime
    cache = ROOT / "runtime" / "runtime-archives" / f"strata-{strata_runtime.VERSION}"
    cache.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True)
    for spec in (strata_runtime.SOURCE, strata_runtime.GGUF_PY):
        shutil.copy2(strata_runtime._fetch(spec, cache), target / spec["name"])
    engine_archive = strata_runtime._fetch(strata_runtime.ENGINE, cache)
    engine_dir = target / "engine"
    engine_dir.mkdir(parents=True)
    strata_runtime._extract_engine(engine_archive, engine_dir, skip_shared_cuda=True)
    engine_files = {
        p.relative_to(engine_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(engine_dir.rglob("*")) if p.is_file()
    }
    engine_manifest = {
        "version": strata_runtime.VERSION,
        "engine_version": strata_runtime.ENGINE_VERSION,
        "archive_sha256": strata_runtime.ENGINE["sha256"],
        "shared_llama_cuda": True,
        "files": engine_files,
    }
    (engine_dir / "manifest.json").write_text(json.dumps(engine_manifest, indent=2), encoding="utf-8")
    wheels = target / "wheels"
    subprocess.run([sys.executable, "-m", "pip", "download", "--require-hashes", "--no-deps", "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp",
                    "--disable-pip-version-check", "-d", str(wheels), "-r", str(strata_runtime.LOCK)], check=True)
    shutil.copy2(strata_runtime.LOCK, target / strata_runtime.LOCK.name)
    record = {"version": strata_runtime.VERSION, "engine_version": strata_runtime.ENGINE_VERSION,
              "shared_llama_cuda": True, "wheels": sorted(p.name for p in wheels.glob("*.whl"))}
    (target / "manifest.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def bundle_seppia(target: Path) -> dict:
    """Unpack Seppia's pinned Windows CUDA 13.4 binary (omitting duplicate CUDA 13 DLLs
    shared from runtime/llama) so Full installs have Qwen4 ready immediately without
    bloating the installer with an incompressible zip or a second 471 MB cublasLt DLL."""
    sys.path.insert(0, str(ROOT))
    from harness import seppia_runtime
    cache = ROOT / "runtime" / "runtime-archives" / f"seppia-{seppia_runtime.VERSION}-{seppia_runtime.CUDA_VARIANT}"
    cache.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True)
    archive = seppia_runtime._fetch(seppia_runtime.ENGINE, cache)
    seppia_runtime._extract_seppia(archive, target, skip_shared_cuda=True)
    marker = {
        "version": seppia_runtime.VERSION,
        "release": seppia_runtime.RELEASE_TAG,
        "cuda_variant": seppia_runtime.CUDA_VARIANT,
        "shared_llama_cuda": True,
        "engine": seppia_runtime.ENGINE["sha256"],
        "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (target / seppia_runtime.MARKER).write_text(json.dumps(marker, indent=2), encoding="utf-8")
    exe = target / "seppia.exe"
    return {
        "version": seppia_runtime.VERSION,
        "cuda_variant": seppia_runtime.CUDA_VARIANT,
        "shared_llama_cuda": True,
        "archive_sha256": seppia_runtime.ENGINE["sha256"],
        "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
    }


def bundle_infernix(target: Path) -> dict:
    """Infernix's pinned Windows archive so Full/offline installs unpack it without the internet."""
    sys.path.insert(0, str(ROOT))
    from harness import infernix_runtime
    cache = ROOT / "runtime" / "runtime-archives" / f"infernix-{infernix_runtime.VERSION}"
    cache.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True)
    archive = infernix_runtime._fetch(infernix_runtime.ENGINE, cache)
    shutil.copy2(archive, target / infernix_runtime.ENGINE["name"])
    record = {"version": infernix_runtime.VERSION, "archive": infernix_runtime.ENGINE["name"],
              "sha256": infernix_runtime.ENGINE["sha256"]}
    (target / "manifest.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def build():
    if sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
        raise RuntimeError("Full must be built using 64-bit Python 3.12")
    version = (ROOT / "installer/version.txt").read_text().strip()
    destination = ROOT / "build" / ("full-payload-" + version)
    destination.parent.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="full-payload-building-", dir=destination.parent))
    base = Path(sys.base_prefix)
    python = target / "python"
    python.mkdir(exist_ok=True)
    for pattern in ("python*.exe", "python*.dll", "vcruntime*.dll", "LICENSE.txt"):
        for source in base.glob(pattern):
            shutil.copy2(source, python / source.name)
    for folder in ("DLLs", "Lib", "tcl"):
        shutil.copytree(base / folder, python / folder, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc"))
    packages = target / "packages"
    packages.mkdir(exist_ok=True)
    copied = set()
    for line in (ROOT / "requirements-windows-py312.lock").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        requirement = Requirement(line)
        distribution = metadata.distribution(requirement.name)
        if distribution.version not in requirement.specifier:
            raise ValueError(f"Installed version does not match lock: {requirement}")
        site = Path(distribution.locate_file("")).resolve()
        for item in distribution.files or []:
            source = Path(distribution.locate_file(item)).resolve()
            if not source.is_relative_to(site) or not source.is_file() or source.suffix in (".pyc", ".pyo"):
                continue
            relative = source.relative_to(site)
            if relative in copied:
                continue
            package_file = packages / relative
            package_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, package_file)
            copied.add(relative)
    shutil.copytree(ROOT / "runtime/llama", target / "llama", dirs_exist_ok=True)
    strata = bundle_strata(target / "strata-offline")
    seppia = bundle_seppia(target / "seppia")
    infernix = bundle_infernix(target / "infernix-offline")
    # App-local MSVC runtime: do not rely on a machine-wide VC++ installation.
    crt = target / "crt"
    crt.mkdir()
    system = Path(os.environ["SystemRoot"]) / "System32"
    release_crt = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
                   "msvcp140_codecvt_ids.dll", "vcruntime140.dll", "vcruntime140_1.dll",
                   "vcruntime140_threads.dll", "concrt140.dll")
    for name in release_crt:
        source = system / name
        if source.is_file():
            for directory in (crt, python, target / "llama", target / "seppia"):
                shutil.copy2(source, directory / name)
    for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        if not (crt / name).exists():
            raise FileNotFoundError(f"Required app-local runtime missing: {name}")
    content = (ROOT / "requirements.txt").read_bytes() + b"\nLOCK\n" + (ROOT / "requirements-windows-py312.lock").read_bytes()
    manifest = {"app_version": version, "python": sys.version.split()[0], "packages_files": len(copied),
                "requirements_digest": hashlib.sha256(content).hexdigest(),
                "strata": strata, "seppia": seppia, "infernix": infernix}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # Swap the new payload in, then drop the old one. Keeping it aside used to be
    # permanent and leaked 1.2 GB of build output per full build.
    previous = None
    if destination.exists():
        previous = destination.with_name(destination.name + "-previous-" + str(time.time_ns()))
        destination.rename(previous)
    target.rename(destination)
    if previous is not None:
        shutil.rmtree(previous, ignore_errors=True)
    # Payloads are version-named, so a version bump would otherwise leave the
    # previous release's 1.2 GB behind for good. Only the current one is useful.
    for stale in destination.parent.glob("full-payload-*"):
        if stale != destination:
            shutil.rmtree(stale, ignore_errors=True)
    print(json.dumps({"path": str(destination), **manifest}, indent=2))


if __name__ == "__main__":
    build()
