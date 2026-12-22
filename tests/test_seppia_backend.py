"""Tests for the Seppia backend, runtime preparation, shared CUDA 13 DLLs, and GPU/RAM profiles."""
from __future__ import annotations

import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from harness import gpu, hardware, seppia_backend, seppia_runtime, servermgmt
from harness.config import Config, load_config
from harness.hardware import Hardware
from harness.web_api import _speculative_label

GIB = 1024**3
IQ4 = "qwen4_iq4"
Q5 = "qwen4_q5"

BLACKWELL_32_R64 = Hardware(
    "Intel64", 20, 20, tuple(range(8)), tuple(range(20)),
    64 * GIB, 48 * GIB, "NVIDIA GeForce RTX 5090", "GPU-5090", "610.88",
    int(31.84 * GIB), int(29.0 * GIB), "12.0",
)
ADA_24_R48 = Hardware(
    "Intel64", 16, 16, tuple(range(16)), tuple(range(16)),
    48 * GIB, 36 * GIB, "NVIDIA GeForce RTX 4090", "GPU-4090", "591.44",
    int(23.98 * GIB), int(21.0 * GIB), "8.9",
)
AMPERE_16_R32 = Hardware(
    "Intel64", 8, 8, tuple(range(8)), tuple(range(8)),
    32 * GIB, 24 * GIB, "NVIDIA GeForce RTX 3080", "GPU-3080", "580.97",
    int(15.98 * GIB), int(14.5 * GIB), "8.6",
)
TURING_11 = Hardware(
    "Intel64", 8, 8, tuple(range(8)), tuple(range(8)),
    32 * GIB, 24 * GIB, "NVIDIA GeForce RTX 2080 Ti", "GPU-2080", "591.44",
    int(11.0 * GIB), int(9.8 * GIB), "7.5",
)
AMPERE_OLD_DRV = Hardware(
    "Intel64", 8, 8, tuple(range(8)), tuple(range(8)),
    32 * GIB, 24 * GIB, "NVIDIA GeForce RTX 3090", "GPU-3090", "576.12",
    int(23.98 * GIB), int(21.0 * GIB), "8.6",
)


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buf.getvalue()


class SeppiaInstallation:
    """Temporary Marvin root with Seppia executable, shared runtime/llama CUDA 13 DLLs, and Qwen4 placeholders."""

    def __init__(self, *, with_shared_llama_dlls: bool = True):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.cfg = Config(copy.deepcopy(load_config().data), self.root)
        paths = [
            seppia_backend.server_exe(self.cfg),
            self.cfg.model_file(IQ4),
            self.cfg.model_file(Q5),
            self.cfg.mmproj_file(IQ4),
            self.cfg.model_root(IQ4) / "Qwen4-35B-A3B/dflash2/config.json",
            self.cfg.model_root(IQ4) / "Qwen4-35B-A3B/dflash2/model.safetensors",
        ]
        if with_shared_llama_dlls:
            llama_dir = self.cfg.path("paths.llama_dir")
            paths.append(llama_dir / "llama-server.exe")
            for dll in seppia_backend.CUDA13_REQUIRED_DLLS:
                paths.append(llama_dir / dll)
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
        self.cfg.path("paths.runtime_dir").mkdir(parents=True, exist_ok=True)

    def close(self):
        self.temp.cleanup()


class SeppiaHardwareAndCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cfg = Config(copy.deepcopy(load_config().data), Path(self.temp.name))
        self.addCleanup(self.temp.cleanup)

    def test_qwen4_models_use_seppia_backend_and_reuse_models_dir(self):
        for key in (IQ4, Q5):
            self.assertEqual(self.cfg.backend(key), "seppia")
            self.assertEqual(self.cfg.model_root(key), self.cfg.path("paths.models_dir"))
            # Exact int8/bf16 KV only — never sparse BasinKV or lossy NVFP4.
            for name, prof in self.cfg.kv_cache_profiles(key).items():
                self.assertIn(prof["cache_type"], ("int8", "bf16"), f"{key}:{name}")

    def test_ampere_plus_and_driver_580_availability_gate(self):
        self.assertTrue(hardware.is_ampere_or_newer(BLACKWELL_32_R64))
        self.assertTrue(hardware.is_ampere_or_newer(ADA_24_R48))
        self.assertTrue(hardware.is_ampere_or_newer(AMPERE_16_R32))
        self.assertFalse(hardware.is_ampere_or_newer(TURING_11))

        self.assertEqual(gpu.model_availability(self.cfg, IQ4, hardware=BLACKWELL_32_R64), (True, None))
        self.assertEqual(gpu.model_availability(self.cfg, Q5, hardware=ADA_24_R48), (True, None))
        ok_turing, reason_turing = gpu.model_availability(self.cfg, IQ4, hardware=TURING_11)
        self.assertFalse(ok_turing)
        self.assertIn("RTX 30", reason_turing)
        ok_drv, reason_drv = gpu.model_availability(self.cfg, IQ4, hardware=AMPERE_OLD_DRV)
        self.assertFalse(ok_drv)
        self.assertIn("580", reason_drv)

    def test_q5_is_offered_on_24gb_and_iq4_gets_256k_exact_int8_on_16gb(self):
        with patch.object(gpu, "installed_ram_gib", return_value=64.0), \
             patch("harness.hardware.detect_hardware", return_value=ADA_24_R48):
            q5_24 = gpu.fitting_profiles(self.cfg, Q5, 24.0)
            self.assertIn("q8_0_256k_g24", q5_24)
            self.assertIn("q8_0_128k_g24", q5_24)
            iq4_16 = gpu.fitting_profiles(self.cfg, IQ4, 16.0)
            self.assertIn("q8_0_256k_g16", iq4_16)
            self.assertEqual(iq4_16["q8_0_256k_g16"]["cache_type"], "int8")
            self.assertEqual(iq4_16["q8_0_256k_g16"]["vision"], "dynamic")


class SeppiaBackendTests(unittest.TestCase):
    def setUp(self):
        self.inst = SeppiaInstallation()
        self.cfg = self.inst.cfg
        self.addCleanup(self.inst.close)

    def test_shared_llama_cuda13_dll_resolution_and_env(self):
        self.assertEqual(seppia_backend.runtime_problems(self.cfg, IQ4), [])
        self.assertEqual(seppia_backend.model_problems(self.cfg, IQ4), [])
        self.assertEqual(seppia_backend.shared_llama_cuda_dir(self.cfg), self.cfg.path("paths.llama_dir"))
        env = seppia_backend.server_env(self.cfg)
        path_key = "PATH" if seppia_backend.WINDOWS else "LD_LIBRARY_PATH"
        self.assertTrue(env[path_key].startswith(str(self.cfg.path("paths.llama_dir"))))
        self.assertNotIn("SEPPIA_API_KEY", env)

    def test_missing_cuda13_dlls_reported_in_runtime_problems(self):
        bare = SeppiaInstallation(with_shared_llama_dlls=False)
        self.addCleanup(bare.close)
        problems = seppia_backend.runtime_problems(bare.cfg, IQ4)
        self.assertTrue(any("CUDA 13" in p for p in problems))

    def test_ram_tier_placement_respects_windows_50pct_pin_limit(self):
        # 64 GB RAM + 32 GB Q5: locked KV (--no-kv-grow --kv-host-budget off --ple-io ram).
        p64 = seppia_backend.placement(self.cfg, Q5, hardware=BLACKWELL_32_R64)
        self.assertEqual(p64["ple_io"], "ram")
        self.assertEqual(p64["kv_host_budget"], "off")
        self.assertFalse(p64["kv_grow"])
        argv64 = seppia_backend.server_argv(self.cfg, Q5, 262144, p64)
        self.assertIn("--no-kv-grow", argv64)
        self.assertEqual(argv64[argv64.index("--kv-host-budget") + 1], "off")
        self.assertEqual(argv64[argv64.index("--ple-io") + 1], "ram")
        self.assertEqual(argv64[argv64.index("--quant") + 1], "kv=int8")
        self.assertIn("--drafter-path", argv64)
        self.assertEqual(argv64[argv64.index("--vision") + 1], "resident")

        # 48 GB RAM + 32 GB Q5: kv-grow on + kv-host-budget 2gb + ple-io ram.
        p48 = seppia_backend.placement(self.cfg, Q5, hardware=ADA_24_R48)
        self.assertEqual(p48["ple_io"], "ram")
        self.assertEqual(p48["kv_host_budget"], "2gb")
        self.assertTrue(p48["kv_grow"])
        argv48 = seppia_backend.server_argv(self.cfg, Q5, 262144, p48)
        self.assertNotIn("--no-kv-grow", argv48)

        # 32 GB RAM + 32 GB Q5: ple-io mmap so pinned RAM stays well under 16 GiB.
        p32 = seppia_backend.placement(self.cfg, Q5, hardware=AMPERE_16_R32)
        self.assertEqual(p32["ple_io"], "mmap")
        self.assertEqual(p32["kv_host_budget"], "2gb")

        # 32 GB RAM + 32 GB IQ4: still uses full UVA ple-io ram + 2gb (12.7 GiB pinned < 16 GiB).
        iq4_32 = seppia_backend.placement(self.cfg, IQ4, hardware=AMPERE_16_R32)
        self.assertEqual(iq4_32["ple_io"], "ram")
        self.assertEqual(iq4_32["kv_host_budget"], "2gb")

    def test_manual_vram_budget_sets_flag_only_when_capped_below_physical_gpu(self):
        self.cfg.set_kv_cache_mode(IQ4, "q8_0_256k_g16")
        self.cfg.data["hardware"]["vram_gb"] = 16
        with patch("harness.gpu.vram_total_gb", return_value=32.0):
            capped = seppia_backend.placement(self.cfg, IQ4, hardware=BLACKWELL_32_R64)
        self.assertEqual(capped.get("vram_budget"), "13gb")
        self.assertEqual(capped["vision"], "dynamic")
        argv = seppia_backend.server_argv(self.cfg, IQ4, 262144, capped)
        self.assertEqual(argv[argv.index("--vram-budget") + 1], "13gb")
        self.assertEqual(argv[argv.index("--vision") + 1], "dynamic")

        # On a real physical 16 GB card with vram_gb="auto", omit --vram-budget so Seppia auto-sizes.
        self.cfg.data["hardware"]["vram_gb"] = "auto"
        auto_p = seppia_backend.placement(self.cfg, IQ4, hardware=AMPERE_16_R32)
        self.assertNotIn("vram_budget", auto_p)

    def test_recovery_ladder_keeps_precision_and_frozen_placement(self):
        self.cfg.set_kv_cache_mode(Q5, "q8_0_256k")
        self.assertEqual(gpu.lower_memory_profiles(self.cfg, Q5), ["q8_0_192k", "q8_0_128k"])
        self.cfg.set_kv_cache_mode(IQ4, "q8_0_256k_g16")
        self.assertEqual(gpu.lower_memory_profiles(self.cfg, IQ4), ["q8_0_128k_g16", "q8_0_64k_g16"])
        self.cfg.set_kv_cache_mode(IQ4, "bf16_256k")
        self.assertEqual(gpu.lower_memory_profiles(self.cfg, IQ4), [])

        frozen = {"model": Q5, "ple_io": "ram", "kv_host_budget": "off", "kv_grow": False, "vision": "resident"}
        self.cfg.data["_recovery_placement"] = frozen
        self.assertEqual(seppia_backend.placement(self.cfg, Q5, hardware=AMPERE_16_R32), frozen)

    def test_owns_process_health_slots_and_speculative_badge(self):
        argv = seppia_backend.server_argv(self.cfg, IQ4, 262144, seppia_backend.placement(self.cfg, IQ4, hardware=BLACKWELL_32_R64))
        exe_name = "seppia.exe" if seppia_backend.WINDOWS else "seppia"
        fake_proc = SimpleNamespace(name=lambda: exe_name, exe=lambda: argv[0], cmdline=lambda: argv)
        self.assertTrue(seppia_backend.owns_process(self.cfg, IQ4, fake_proc))

        prof = self.cfg.kv_cache_profiles(IQ4)["q8_0_256k"]
        self.assertEqual(_speculative_label(self.cfg, IQ4, prof, live=True), "DFlash2")

        with patch("requests.get", return_value=SimpleNamespace(status_code=200, json=lambda: {"ready": True, "running": 1, "waiting": 0})):
            self.assertTrue(seppia_backend.ready(self.cfg))
            self.assertTrue(seppia_backend.slots_processing(self.cfg))
        with patch("requests.get", return_value=SimpleNamespace(status_code=200, json=lambda: {"ready": True, "running": 0, "waiting": 0})):
            self.assertFalse(seppia_backend.slots_processing(self.cfg))


class SeppiaRuntimeInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.cfg = Config(copy.deepcopy(load_config().data), self.root)
        self.addCleanup(self.temp.cleanup)

    def _make_archive(self, cache_dir: Path) -> dict:
        exe_name = "seppia.exe" if seppia_backend.WINDOWS else "seppia"
        files = {
            f"bin/{exe_name}": b"seppia-binary",
            "LICENSE": b"BUSL-1.1",
            "THIRD_PARTY_NOTICES.txt": b"notices",
        }
        for dll in seppia_backend.CUDA13_REQUIRED_DLLS:
            files[f"bin/{dll}"] = b"cuda13-dll"
        raw = zip_bytes(files)
        cache_dir.mkdir(parents=True, exist_ok=True)
        archive_path = cache_dir / seppia_runtime.ENGINE["name"]
        archive_path.write_bytes(raw)
        return {**seppia_runtime.ENGINE, "sha256": hashlib.sha256(raw).hexdigest()}

    def test_install_skips_duplicate_cuda13_dlls_when_llama_dir_provides_them(self):
        llama_dir = self.cfg.path("paths.llama_dir")
        llama_dir.mkdir(parents=True, exist_ok=True)
        for dll in seppia_backend.CUDA13_REQUIRED_DLLS:
            (llama_dir / dll).write_bytes(b"shared-llama-cuda13")
        cache = self.cfg.path("paths.runtime_dir") / "runtime-archives" / f"seppia-{seppia_runtime.VERSION}-{seppia_runtime.CUDA_VARIANT}"
        spec = self._make_archive(cache)
        with patch.object(seppia_runtime, "ENGINE", spec), \
             patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="ok", stderr="")):
            target = seppia_runtime.install(self.cfg, progress=lambda *_: None)
        self.assertTrue(seppia_backend.server_exe(self.cfg).is_file())
        self.assertTrue((target / "LICENSE").is_file())
        for dll in seppia_backend.CUDA13_REQUIRED_DLLS:
            self.assertFalse((target / dll).exists(), f"Should not duplicate {dll} when runtime/llama provides it")
        self.assertTrue(seppia_runtime.installed_record(self.cfg)["shared_llama_cuda"])
        self.assertTrue(seppia_runtime.runtime_current(self.cfg, IQ4))

    def test_install_extracts_bundled_cuda13_dlls_when_llama_dir_absent(self):
        cache = self.cfg.path("paths.runtime_dir") / "runtime-archives" / f"seppia-{seppia_runtime.VERSION}-{seppia_runtime.CUDA_VARIANT}"
        spec = self._make_archive(cache)
        with patch.object(seppia_runtime, "ENGINE", spec), \
             patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="ok", stderr="")):
            target = seppia_runtime.install(self.cfg, progress=lambda *_: None)
        for dll in seppia_backend.CUDA13_REQUIRED_DLLS:
            self.assertTrue((target / dll).is_file(), f"Must extract {dll} when runtime/llama is absent")
        self.assertFalse(seppia_runtime.installed_record(self.cfg)["shared_llama_cuda"])
        self.assertTrue(seppia_runtime.runtime_current(self.cfg, IQ4))

    def test_servermgmt_touch_fingerprint_and_allocation_failure_for_seppia(self):
        inst = SeppiaInstallation()
        self.addCleanup(inst.close)
        fp = servermgmt._model_touch_fingerprint(inst.cfg, IQ4)
        self.assertTrue(fp.startswith("seppia|0.8.2|"))
        log = seppia_backend.server_log(inst.cfg)
        log.write_text("[error] tier::HostRam: exceeds host pin limit 32621.3 MiB\n", encoding="utf-8")
        inst.cfg.data["default_model"] = Q5
        (inst.cfg.path("paths.runtime_dir") / "model-run.json").write_text(json.dumps({
            "model": Q5, "context": 262144, "backend": "seppia", "log_offset": 0,
        }), encoding="utf-8")
        servermgmt.record_allocation_failure(inst.cfg)
        failure = servermgmt.last_failure(inst.cfg)
        self.assertEqual(failure.get("code"), "ram_pressure")


if __name__ == "__main__":
    unittest.main()
