# Release record: Marvin 1.28.0

22 December 2026. Switches `Qwen4-35B-A3B` (`qwen4_iq4` and `qwen4_q5`) to the **Seppia `v0.8.2` (`cu134`)** C++/CUDA inference engine (sharing Marvin's CUDA 13 DLLs from `runtime/llama/` with zero duplication), unlocks `UD-Q5_K_M` 256k on 24 GB GPUs and full 256k exact `int8` + dynamic GPU vision on 16 GB GPUs, and ships self-authoring skills (`manage_skill`, `SkillGuard`, Skills Studio UI), sandboxed read-only tool scripting (`run_tool_script`), large-output spillover (`read_tool_output`), and one-time deterministic `touch_check_model`.

## Highlights

- **Seppia `v0.8.2` (`cu134`) backend for `Qwen4-35B-A3B` (`harness/seppia_backend.py`, `harness/seppia_runtime.py`):**
  - Replaces PolyStrata for `qwen4_iq4` and `qwen4_q5` on NVIDIA RTX 30/40/50 GPUs (Ampere+, driver 580+), reusing all existing GGUF shards, `mmproj-BF16.gguf`, and the 790 MB `DFlash2` drafter in `runtime/models/Qwen4-35B-A3B/`.
  - Shares `cublasLt64_13.dll` and `cudart64_13.dll` from `runtime/llama/` (saving 471 MB on disk; falls back to extracting bundled DLLs if `runtime/llama/` is absent).
  - Measured on RTX 5090 (32 GB VRAM, 64 GB RAM, driver `610.88`):
    - `UD-IQ4_XS` (`256k int8`, shared DLLs): **446.0 / 862.5 tok/s**, **28,509 tok/s** prefill (**8.69 s** @ 249K, 3/3 needles, **68 ms** follow-up / **41 ms TTFT**), **14.7 GiB** RSS. Optional `BF16 · 256k`: **446.4 / 858.7 tok/s** (**24,208 tok/s** prefill, **14.6 GiB** RSS).
    - `UD-Q5_K_M` (`256k int8`, shared DLLs): **387.1–402.1 / 788.8–795.9 tok/s**, **21,883 tok/s** prefill (**11.24 s** @ 248K, 3/3 needles, **92 ms** follow-up), **16.3 GiB** RSS.
  - Automatic RAM-tier tuning (`32 / 48 / 64 GB RAM`) respects Windows' 50% host-RAM pin cap while preserving full zero-copy UVA CUDA-graph speed wherever RAM allows.
  - Expands hardware coverage: `UD-Q5_K_M` 256k now runs on **24 GB GPUs** (`359 / 514 tok/s`), `UD-IQ4_XS` runs **full 256k exact `int8` + dynamic GPU vision** on **16 GB GPUs** (`200–374 / 243–415 tok/s`), and **128k / 64k exact `int8` + dynamic GPU vision** on **12 GB GPUs** (`150 / 156 tok/s`).
- **Self-authoring Skills, `SkillGuard`, `run_tool_script` RPC sandbox & `read_tool_output` (`5f22aa06e`):**
  - Included in this release build together with Skills Studio UI, tolerant tool argument coercion, and one-time deterministic `touch_check_model`.

## Validation

- Automated test suites: `tests/test_core.py` **OK** and full `unittest` suite across all modules (including `test_seppia_backend`, `test_localization`, `test_version_sync`, `test_memory_profiles`, `test_harness_upgrades`, `test_strata_backend`, `test_strata_runtime`, `test_infernix_backend`, `test_skills_and_scripting`) **596/596 OK**.
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.28.0`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled, verifying private Python 3.12.9, locked packages, `llama.cpp` build `12974`, bundled Seppia `0.8.2` (`cu134`), bundled Strata `0.2.17`, and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.28.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`), obsolete `runtime/polystrata` removed, `runtime/seppia` prepared from the bundled offline archive (`shared_llama_cuda: true`), all 10 installed models `model_ready == True`, `memory/brain.ncm.sqlite3` preserved, and live `qwen4_q5` start/reply/stop verified (`[touch-check OK]`, 24 s load, 0 MiB VRAM leak).

## Build Assets

Built in `dist/` and recorded in `release-1.28.0.json`:

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-1.28.0-Minimal.exe | 54,262,360 | `b8f5b8eaab452ba892c7e42d1d2dc3ee4600bfe26ffd75e91794422f102b1db2` |
| Marvin-Setup-1.28.0-Full.exe | 2,644,721,265 | `12b164aed147497cab64783d82d66626e775391f9bd702bc25db373c18d498c9` |
| Marvin-Manual-EN.pdf | 234,257 | `fc4da4a4775c9d6e77a239e630cbb61744903552f3507928e2a5d599a3713aed` |
| Marvin-Manual-CS.pdf | 232,100 | `64d372f4924ef219a0d640f8b6c84617f4649a2af9eb1818f3c4f6f15e1017d9` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.27.0` was refreshed from the upgraded local installation (`offline_backup.py refresh --runtime-root %LOCALAPPDATA%\QwenHarness --exclude-models strata/models/IQ2_XS,strata/packs/iq2_xs,strata/conversation-spill --quarantine build\backup-quarantine`) and renamed to `Marvin-Offline-Backup-1.28.0`:

- Replaced `Marvin-Setup-1.27.0-Full.exe` with `Marvin-Setup-1.28.0-Full.exe`, updated both manuals and install guides, added `payload/runtime/seppia/` (`seppia.exe` + notices + `.marvin-seppia.json`), and quarantined obsolete `payload/runtime/polystrata/` files.
- Updated `runtime/offline-backup-path.txt` pointers in both the source repository and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.28.0`.
- `offline_backup.py verify` passed for all **3,518** recorded files (`0` errors, `348,400,399,585` bytes).
