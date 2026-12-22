# Release record: Marvin 1.28.0

22 December 2026. Switches `Qwen4-35B-A3B` (`qwen4_iq4` and `qwen4_q5`) to the **Seppia `v0.8.2` (`cu134`)** C++/CUDA inference engine (sharing Marvin's CUDA 13 DLLs from `runtime/llama/` with zero duplication), unlocks `UD-Q5_K_M` 256k on 24 GB GPUs and full 256k exact `int8` + dynamic GPU vision on 16 GB GPUs, deduplicates CUDA 13 cuBLAS DLLs across Seppia and Strata in the Full installer (shrinking `Marvin-Setup-Full.exe` to `1.72 GiB`), and ships self-authoring skills (`manage_skill`, `SkillGuard`, Skills Studio UI), sandboxed read-only tool scripting (`run_tool_script`), large-output spillover (`read_tool_output`), and one-time deterministic `touch_check_model`.

## Highlights

- **Seppia `v0.8.2` (`cu134`) backend for `Qwen4-35B-A3B` (`harness/seppia_backend.py`, `harness/seppia_runtime.py`):**
  - Replaces PolyStrata for `qwen4_iq4` and `qwen4_q5` on NVIDIA RTX 30/40/50 GPUs (Ampere+, driver 580+), reusing all existing GGUF shards, `mmproj-BF16.gguf`, and the 790 MB `DFlash2` drafter in `runtime/models/Qwen4-35B-A3B/`.
  - Shares `cublasLt64_13.dll` and `cudart64_13.dll` from `runtime/llama/` (saving 471 MB on disk; falls back to extracting bundled DLLs if `runtime/llama/` is absent). Full installs ship `runtime/seppia/` preinstalled ready to launch.
  - Measured on RTX 5090 (32 GB VRAM, 64 GB RAM, driver `610.88`):
    - `UD-IQ4_XS` (`256k int8`, shared DLLs): **446.0 / 862.5 tok/s**, **28,509 tok/s** prefill (**8.69 s** @ 249K, 3/3 needles, **68 ms** follow-up / **41 ms TTFT**), **14.7 GiB** RSS. Optional `BF16 · 256k`: **446.4 / 858.7 tok/s** (**24,208 tok/s** prefill, **14.6 GiB** RSS).
    - `UD-Q5_K_M` (`256k int8`, shared DLLs): **387.1–402.1 / 788.8–795.9 tok/s**, **21,883 tok/s** prefill (**11.24 s** @ 248K, 3/3 needles, **92 ms** follow-up), **16.3 GiB** RSS.
  - Automatic RAM-tier tuning (`32 / 48 / 64 GB RAM`) respects Windows' 50% host-RAM pin cap while preserving full zero-copy UVA CUDA-graph speed wherever RAM allows.
  - Expands hardware coverage: `UD-Q5_K_M` 256k now runs on **24 GB GPUs** (`359 / 514 tok/s`), `UD-IQ4_XS` runs **full 256k exact `int8` + dynamic GPU vision** on **16 GB GPUs** (`200–374 / 243–415 tok/s`), and **128k / 64k exact `int8` + dynamic GPU vision** on **12 GB GPUs** (`150 / 156 tok/s`).
- **Full installer CUDA 13 DLL deduplication (`ce2d5406b`):**
  - Preinstalls unpacked `runtime/seppia/` and deduplicates `runtime/strata-offline/engine/` against `runtime/llama/`'s CUDA 13 DLLs (`cublasLt64_13.dll`, `cublas64_13.dll`, `cudart64_13.dll`), reducing `Marvin-Setup-Full.exe` from `2.46 GiB` to **`1.72 GiB`** (`1,846,516,551` bytes — smaller than `v1.27.0` and well below GitHub Releases' `2 GiB` asset limit).
- **Self-authoring Skills, `SkillGuard`, `run_tool_script` RPC sandbox & `read_tool_output` (`5f22aa06e`):**
  - Included in this release build together with Skills Studio UI, tolerant tool argument coercion, and one-time deterministic `touch_check_model`.

## Validation

- Automated test suites: `tests/test_core.py` **OK**, full `unittest` suite **596/596 OK**, plus targeted packaging/backend regression run (`test_full_bootstrap`, `test_runtime_support`, `test_seppia_backend`, `test_strata_backend`, `test_strata_runtime`, `test_localization`, `test_version_sync`) **142/142 OK**.
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.28.0`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled (`PATH=System32`), verifying private Python 3.12.9, locked packages, `llama.cpp` build `12974`, preinstalled Seppia `0.8.2` (`cu134`, live `--help` against relocated `runtime/llama`), deduplicated offline Strata `0.2.17` (live `--help` against relocated `runtime/llama`), and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via final `Marvin-Setup-1.28.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`): stale `runtime/polystrata-offline` and `runtime/seppia-offline` removed, `runtime/seppia` preinstalled (`shared_llama_cuda: true`, `validate_runtime` OK), deduplicated `runtime/strata-offline/engine` verified, all 10 installed models `model_ready == True`, `memory/brain.ncm.sqlite3` preserved, and live `qwen4_q5` start/reply/stop verified (`[touch-check OK]`, 24 s load, 0 MiB VRAM leak).

## Release Assets

Staged in `dist/release-1.28.0/` and recorded in `release-1.28.0.json` (application build commit `ce2d5406b`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,263,517 | `d882b9fcc8f519e78a49c658864d9bd277e98d9d4e60d5101f6a735cc35623c8` |
| Marvin-Setup-Full.exe | 1,846,516,551 | `c06e27239c4e7c783b0be4e4b461fb920bf229b4906558b8b66175f803020944` |
| Marvin-Manual-EN.pdf | 234,257 | `fc4da4a4775c9d6e77a239e630cbb61744903552f3507928e2a5d599a3713aed` |
| Marvin-Manual-CS.pdf | 232,100 | `64d372f4924ef219a0d640f8b6c84617f4649a2af9eb1818f3c4f6f15e1017d9` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `163d4277569ba8bf693b83b15bf8411b019f12e695914000f5392cae756cf529` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.27.0` was refreshed from the upgraded local installation and updated via `offline_backup.py attach-installer` with the final `1.72 GiB` `Marvin-Setup-1.28.0-Full.exe`, renamed to `Marvin-Offline-Backup-1.28.0`:

- Replaced `Marvin-Setup-1.27.0-Full.exe` with the published `Marvin-Setup-1.28.0-Full.exe` (`c06e27239c4e7c783b0be4e4b461fb920bf229b4906558b8b66175f803020944`), updated both manuals and install guides, added `payload/runtime/seppia/` (`seppia.exe` + notices + `.marvin-seppia.json`), and quarantined obsolete `payload/runtime/polystrata/` files.
- Updated `runtime/offline-backup-path.txt` pointers in both the source repository and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.28.0`.
- All **3,518** recorded files verified (`0` errors, `347,602,194,871` bytes total).

## GitHub publication verification

- Published as latest release [`v1.28.0`](https://github.com/petrsajner/marvin/releases/tag/v1.28.0) on `2026-12-22T02:06:36Z`.
- Release tag target commit: `ce2d5406b` (on `main`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.28.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.28.0` and matches `dist/release-1.28.0/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `c06e27239c4e7c783b0be4e4b461fb920bf229b4906558b8b66175f803020944`).
- Removed local `dist/` and `build/` staging directories after publication and verification.
