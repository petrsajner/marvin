# Release record: Marvin 1.26.0

6 December 2026. Migrates **Qwen4-35B-A3B** (`qwen4_iq4` and `qwen4_q5`) to **PolyStrata** (`v0.2.20-poly.10-hotfix`, `strata-poly.exe 0.1.66`) with `RadixArk/Qwen4-35B-A3B-Dflash2` speculative decoding and adds a 3-layer mode-adaptive anti-overthinking architecture without breaking KV prefix caching.

## Highlights

- **Qwen4-35B-A3B on PolyStrata + DFlash2 (`261–366 tok/s`, 256k Q8):**
  - Reuses the existing `Qwen4-35B-A3B` GGUFs (`UD-IQ4_XS`, `UD-Q5_K_M`, `mmproj-BF16.gguf`) under `runtime/models/Qwen4-35B-A3B/` (`models_root: "paths.models_dir"`) and reuses `runtime/llama` CUDA 13 DLLs (`lib_dirs`) with zero duplication. Classic Strata `0.2.17` (`runtime/strata`) remains untouched for Flash-Next.
  - Launches `strata-poly.exe` with `--vram-pool --vram-reserve-mib 1100` (adding reserve headroom when a manual `hardware.vram_gb` cap is set below physical GPU capacity) for flat Windows VRAM usage and zero RAM growth across multi-turn sessions.
  - Measured 12–32 GB profiles (48/96 GB derived): `qwen4_q5` (`Q8 · 256k` at 261/345 tok/s, `192k`, `128k`, opt-in `BasinKV · 256k`) and `qwen4_iq4` (32 GB `256k Q8 / F16`, 24 GB `256k Q8 + GPU vision`, 16 GB `128k Q8 / 256k BasinKV`, 12 GB `128k Q8 + embedded MTP / 256k BasinKV + DFlash2`).
  - Full installer bundles `polystrata-offline` (reusing `strata-offline/wheels`) and `scripts/offline_backup.py` backs up and relocates `runtime/polystrata/.venv`.
- **3-layer anti-overthinking (KV prefix cache preserved):**
  - **Mode-adaptive `Thinking: Auto` (new default):** resolves to `low` in Discussion/Writing and `high` in Research/Development/Computer on Qwen4, while keeping `xhigh` on Qwen 3.8, Bonsai 2.5, and Flash-Next. Explicit manual choices (`Deep` / `Balanced` / `Light` / `None`) always override.
  - **Server-side loop recovery & explicit sampling:** enables `"reasoning_loop_recovery": "recover"` in generated PolyStrata configs and keeps `preserve_thinking=true` so cached follow-up turns stay at 0.24–0.50 s.
  - **Effort-aware `ReasoningLoopGuard`:** adds non-verbatim self-doubt circling and soft character ceilings for `low` and `medium`/`high`, leaving explicit `xhigh` unconstrained except for exact 4× verbatim loops.

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, full `unittest` suite across all non-GUI modules (including `test_strata_backend`, `test_strata_runtime`, `test_memory_profiles`, `test_harness_upgrades`, `test_server_launch`, `test_version_sync`, `test_localization`) **546/546 OK** (911/911 total).
- Live RTX 5090 GPU smoke test through `servermgmt.start(cfg, "qwen4_q5")` + `LLMClient`: loaded 256k Q8 + DFlash2 + GPU vision in 37 s (`30.5 / 31.8 GiB VRAM`), `discussion` (`auto -> low`) Czech reply in 1.87 s (95-char thinking, zero overthinking), `development` (`auto -> high`) tool call in 0.32 s, GPU vision OCR in 0.33 s, clean unload/stop.
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.26.0`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled, verifying private Python 3.12, locked packages, `llama.cpp` build `12974`, bundled PolyStrata `0.2.20-poly.10-hotfix`, bundled Strata `0.2.17`, and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.26.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`). Confirmed `APP_VERSION == "1.26.0"`, 100% offline PolyStrata `.venv` preparation from `runtime/polystrata-offline` + `runtime/strata-offline/wheels`, `runtime_problems == []`, `model_problems == []` for both `qwen4_q5` and `qwen4_iq4`, all 10 installed models `model_ready == True`, and live API returning `qwen4_q5` on `q8_0_256k` (`DFlash2`) with `thinking == "auto"`.

## Release Assets

Staged in `dist/release-1.26.0/` and recorded in `release-1.26.0.json` (application build commit `6e7e2dc6`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,206,594 | `afceac106c7364358516a50eb73b57c1d9ca611769114c6478cc45132e431b84` |
| Marvin-Setup-Full.exe | 2,006,211,685 | `deb78b8501f65218fcb50dfe347b8b7803f22c3fb8e5602a77c5284f47137656` |
| Marvin-Manual-EN.pdf | 233,367 | `2f4ee0aa49e8b998eebc08666795e7d658ea5c5a5b1a306fd475aa47c398d554` |
| Marvin-Manual-CS.pdf | 230,965 | `53cac2ae8727850801173e7b7532c7a37ced90fb34507db9dd4b380d9799ddd6` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `acd011675d9e6e3050677a89c42c1a1f3e3fdaafd73994a7a80e893f982a4ce1` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.25.1` was refreshed from the upgraded installation (`offline_backup.py refresh --runtime-root %LOCALAPPDATA%\QwenHarness --exclude-models strata/models/IQ2_XS,strata/packs/iq2_xs,strata/conversation-spill --quarantine build\backup-quarantine`) and automatically renamed to `Marvin-Offline-Backup-1.26.0`:

- Replaced `Marvin-Setup-1.25.1-Full.exe` with `Marvin-Setup-1.26.0-Full.exe`, updated manuals and install guides, added `Qwen4-35B-A3B/dflash2/`, `Qwen4-35B-A3B/tokenizer/`, and `runtime/polystrata/`, and retained all unchanged models, engines, and the Python dependency archive.
- Updated `runtime/offline-backup-path.txt` pointers in both the source repository and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.26.0`.
- `offline_backup.py verify` passed for all **6,831** recorded files (0 errors, `347,292,957,353` bytes).

## GitHub publication verification

- Published as latest release [`v1.26.0`](https://github.com/petrsajner/marvin/releases/tag/v1.26.0) on `2026-12-05T22:18:23Z`.
- Release tag target commit: `0c9cb968` (application build commit: `6e7e2dc6`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.26.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.26.0` and matches `dist/release-1.26.0/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `deb78b8501f65218fcb50dfe347b8b7803f22c3fb8e5602a77c5284f47137656`).
- Removed local `dist/` and `build/` staging directories after publication and verification.

