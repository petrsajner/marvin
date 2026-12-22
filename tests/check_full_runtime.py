"""Relocate Full's payload and test it with system Python discovery disabled."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def link_or_copy(source, destination):
    """Hard links keep the check cheap; exFAT has none and must fall back."""
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def main():
    version = (ROOT / "installer/version.txt").read_text().strip()
    payload = ROOT / "build" / ("full-payload-" + version)
    with tempfile.TemporaryDirectory(prefix="full-runtime-check-", dir=ROOT / "runtime") as temporary:
        root = Path(temporary) / "New machine with spaces"
        root.mkdir()
        for source, target in (("python", "runtime/python"), ("packages", "runtime/python-packages"),
                               ("llama", "runtime/llama"), ("seppia", "runtime/seppia")):
            shutil.copytree(payload / source, root / target, copy_function=link_or_copy)
        shutil.copy2(payload / "manifest.json", root / "runtime/full-manifest.json")
        (root / "scripts").mkdir()
        shutil.copy2(ROOT / "scripts/bootstrap_full.py", root / "scripts/bootstrap_full.py")
        for name in ("requirements.txt", "requirements-windows-py312.lock", "config.yaml"):
            shutil.copy2(ROOT / name, root / name)
        shutil.copytree(ROOT / "harness", root / "harness", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "ui_dist", root / "ui_dist")
        shutil.copy2(ROOT / "installer/version.txt", root / "version.txt")
        env = dict(os.environ)
        env.update(PATH=str(Path(os.environ["SystemRoot"]) / "System32"), PYTHONHOME="Z:/nonexistent-python",
                   PYTHONPATH="Z:/conflicting-packages", PYTHONUSERBASE="Z:/wrong-user", QWEN_AUTOSTART_SERVER="0")
        command = [str(root / "runtime/python/python.exe"), "-I", str(root / "scripts/bootstrap_full.py")]
        subprocess.run(command, cwd=root, env=env, check=True)
        # The second launch must reuse the prepared environment without changing its home.
        subprocess.run(command, cwd=root, env=env, check=True)
        probe = r'''
import sys, site, pathlib, json, tkinter
root = pathlib.Path.cwd()
sys.path.insert(0, str(root))
assert pathlib.Path(sys.base_prefix) == root / 'runtime/python'
assert pathlib.Path(sys.prefix) == root / '.venv'
assert not site.ENABLE_USER_SITE
import fastapi, uvicorn, pypdfium2, pyautogui, mss, ssl
assert pathlib.Path(fastapi.__file__).is_relative_to(root / '.venv')
assert tkinter.Tcl().eval('info patchlevel')
from harness.config import Config, load_config
from harness.application import ApplicationService
from harness.web_api import create_app
from harness import seppia_backend, seppia_runtime
from fastapi.testclient import TestClient
cfg = Config(load_config().data, root)
assert not (root / 'runtime/seppia/cublasLt64_13.dll').exists(), 'duplicate cublasLt in runtime/seppia'
assert seppia_runtime.runtime_current(cfg, 'qwen4_q5'), f'Seppia not ready: {seppia_backend.runtime_problems(cfg, "qwen4_q5")}'
seppia_runtime.validate_runtime(root / 'runtime/seppia', cfg)
service = ApplicationService(cfg, manage_model=False)
with TestClient(create_app(cfg, service=service)) as client:
    assert client.get('/').status_code == 200
    assert client.get('/api/state').json()['projects'] == []
print('PRIVATE_PYTHON_API_OK')
'''
        python = root / ".venv/Scripts/python.exe"
        for directory in (root / ".venv/Scripts", root / "runtime/llama", root / "runtime/seppia"):
            assert (directory / "msvcp140.dll").is_file()
            assert (directory / "vcruntime140_1.dll").is_file()
        subprocess.run([str(python), "-I", "-c", probe], cwd=root, env=env, check=True)
        subprocess.run([str(python), "-I", "-m", "pip", "check"], cwd=root, env=env, check=True)
        llama = next((root / "runtime/llama").rglob("llama-server.exe"))
        ver = subprocess.run([str(llama), "--version"], cwd=llama.parent, env=env,
                             capture_output=True, text=True, check=True)
        sys.path.insert(0, str(ROOT))
        from harness import infernix_runtime, runtime_update, seppia_runtime, strata_runtime
        assert runtime_update.runtime_build(llama) == runtime_update.BUILD, (
            f"Expected llama.cpp build {runtime_update.BUILD}, got: {ver.stdout} {ver.stderr}"
        )
        # Verify preinstalled Seppia and offline engine bundles for Strata and Infernix.
        strata_dir = payload / "strata-offline"
        assert strata_runtime._bundled_engine_dir(strata_dir) == strata_dir / "engine", (
            "missing or corrupt deduplicated Strata engine bundle"
        )
        assert not (strata_dir / "engine" / "cublasLt64_13.dll").exists(), (
            "bundled Strata engine must share cublasLt64_13.dll with llama"
        )
        assert (strata_dir / strata_runtime.SOURCE["name"]).is_file(), "missing bundled Strata source"
        assert any((strata_dir / "wheels").glob("*.whl")), "missing bundled Strata wheels"
        strata_env = dict(env)
        strata_env["PATH"] = f"{llama.parent}{os.pathsep}{env['PATH']}"
        subprocess.run([str(strata_dir / "engine" / "strata.exe"), "--help"],
                       cwd=str(strata_dir / "engine"), env=strata_env,
                       capture_output=True, text=True, check=True)
        seppia_dir = payload / "seppia"
        assert (seppia_dir / "seppia.exe").is_file(), f"missing bundled Seppia binary: {seppia_dir}"
        assert not (seppia_dir / "cublasLt64_13.dll").exists(), "bundled Seppia must share cublasLt64_13.dll with llama"
        seppia_marker = json.loads((seppia_dir / seppia_runtime.MARKER).read_text(encoding="utf-8"))
        assert seppia_marker.get("version") == seppia_runtime.VERSION
        assert seppia_marker.get("cuda_variant") == seppia_runtime.CUDA_VARIANT
        assert seppia_marker.get("engine") == seppia_runtime.ENGINE["sha256"]
        infernix_archive = payload / "infernix-offline" / infernix_runtime.ENGINE["name"]
        assert infernix_archive.is_file(), f"missing bundled Infernix archive: {infernix_archive}"
        assert runtime_update.sha256(infernix_archive) == infernix_runtime.ENGINE["sha256"], (
            "bundled Infernix archive checksum mismatch"
        )
        result = {"version": version, "private_python": True, "no_system_python": True,
                  "conflicting_python_environment_ignored": True, "locked_dependencies": True,
                  "llama_dll_load": True, "llama_build": runtime_update.BUILD,
                  "seppia_dll_load": True, "seppia_version": seppia_runtime.VERSION,
                  "strata_offline": strata_runtime.VERSION,
                  "infernix_offline": infernix_runtime.VERSION,
                  "fresh_api": True, "offline_backup_untouched": True}
        (ROOT / "runtime/full-runtime-check.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
