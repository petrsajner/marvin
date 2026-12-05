# Release record: Marvin 1.25.0

5 December 2026. Upgraded bundled `llama.cpp` from `b12359` to **`b12974`** (Windows CUDA 13.5) and added **Qwen4-35B-A3B** (`UD-IQ4_XS` and `UD-Q5_K_M`, Unsloth Dynamic 2.0 GGUF, Apache 2.0) with measured 12–96 GB VRAM profiles, embedded MTP speculative decoding, lazy mmap Engram loading, bounded host prompt caching (`--cache-ram 2048`), and `medium -> high` reasoning-effort template mapping.

## Highlights

- **Bundled `llama.cpp b12974` runtime (CUDA 13.5 x64):**
  - Supports the hybrid GDN+MoE+Engram `qwen4` architecture, `--load-mode mmap --lazy-mode on`, and embedded MTP with 0 post-image graph reallocations and 0 private memory leak across multi-turn sessions.
  - Regression smoke-tested on existing `Qwen3.8-27B-UD-Q5_K_M` + external MTP draft (`108.5 tok/s`, draft acceptance `32/52`).
- **Qwen4-35B-A3B (`qwen4_q5` & `qwen4_iq4`, pinned revision `85a51187d937d87d799be9a10fa30732ee31432c`):**
  - **`qwen4_q5` (`UD-Q5_K_M`, 43.3 GB incl. BF16 vision, 32–96 GB GPUs):** fits **192k Q8 completely in 32 GB VRAM with GPU vision** (`29.20 GiB`, 160–163 tok/s, 6,539 tok/s prefill), offers **256k Q8** via `--n-cpu-moe 4` (`28.15 GiB`, 128 tok/s, `min_ram_gb=32`), **128k Q8 + embedded MTP** (`29.82 GiB`, 202 tok/s), and a 64k recovery floor.
  - **`qwen4_iq4` (`UD-IQ4_XS`, 32.9 GB incl. BF16 vision, 12–96 GB GPUs):** full VRAM on 32 GB (**256k / 192k Q8 + embedded MTP** at 193–204 tok/s, **F16 128k**); 24 GB (**256k** via `--n-cpu-moe 6` / **128k** / **64k GPU vision**); 16 GB (**128k / 64k** via `--n-cpu-moe 18`, 75–78 tok/s); 12 GB (**128k / 64k / 32k** via `--n-cpu-moe 28/26`, 57–63 tok/s, `min_ram_gb=32`).
  - Both variants share `mmproj-BF16.gguf` in `Qwen4-35B-A3B/` with separate SHA-256 receipts, cap GDN prompt checkpoints cleanly (`--cache-ram 2048`), use embedded MTP (`--spec-type draft-mtp --spec-draft-n-max 2`) without external draft downloads, and map UI `medium` effort to `high` in `harness/llm.py`.
  - All 6 Phase 0 9-scenario `engine_eval` runs passed **9/9** (`docs/design/2026-12-04-qwen4-35b-a3b-evaluation.md`).
- **Updated documentation, manuals, and installer:**
  - Updated `installer/marvin.iss` model wizard (`qwen4_iq4`, `qwen4_q5`), `README.md`, `docs/design/model-watchlist.md`, `docs/manual/manual_en.md`, `docs/manual/manual_cs.md`, and rebuilt `Marvin-Manual-EN.pdf` (31 pages) and `Marvin-Manual-CS.pdf` (26 pages).

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, `tests.test_server_launch` **39/39 OK** (golden fixture `+2,184/-0` lines for new Qwen4 profiles, 0 changes to existing models), `tests.test_memory_profiles` **29/29 OK**, `tests.test_harness_upgrades` **12/12 OK**, `tests.test_localization` **13/13 OK**, `tests.test_version_sync` **1/1 OK**.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled, verifying private Python 3.12, locked packages, `llama.cpp` build `12974`, bundled Strata `0.2.17`, and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.25.0-Full.exe /VERYSILENT /NORESTART`, replacing old `llama.cpp b12359` cleanly with **`b12974`** (`CUDA0: NVIDIA GeForce RTX 5090`). Confirmed `APP_VERSION == "1.25.0"`, `runtime_build == 12974`, all 3 runtimes current, and all 10 built-in models (`q2`, `bonsai25`, `q3`, `q4`, `q5`, `qwen4_iq4`, `qwen4_q5`, `flash_next_strata`, `qwen27b_infernix`, `flash_next_infernix`) `model_ready == True`.

## Release Assets

Staged in `dist/release-1.25.0/` and recorded in `release-1.25.0.json` (application build commit `6dcb0c57`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,200,022 | `c5fc2b99b8f7b703dbd2c300541ca3921e1ee6a124f512c69a17b7fbb231d991` |
| Marvin-Setup-Full.exe | 1,862,424,956 | `129cdeecb874ffb9226c5e44d4c850ccdbfbd3f693f63ce8343990694ca18f65` |
| Marvin-Manual-EN.pdf | 233,094 | `fc36f58179ce6242a477f2bd4d6aad190d589c74e5d9842ddb8bc5606f5143f5` |
| Marvin-Manual-CS.pdf | 230,424 | `1ee77f4b2ca7be7f95051ff4b36a22c7d4a48ef44a1e378ec859f58cbe595626` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `606706935f7a520e98df996c239300c9812090a2e375332959f9caaac3a1ec6f` |

## Offline Package Refresh & Cleanup

`Marvin-Offline-Backup-1.24.0` was refreshed from the upgraded installation (`offline_backup.py refresh --runtime-root %LOCALAPPDATA%\QwenHarness --exclude-models strata/models/IQ2_XS,strata/packs/iq2_xs,strata/conversation-spill --quarantine build\backup-quarantine`) and automatically renamed to `Marvin-Offline-Backup-1.25.0`:

- Replaced `Marvin-Setup-1.24.0-Full.exe` with `Marvin-Setup-1.25.0-Full.exe`, replaced `payload/runtime/llama/` (`b12359` -> `b12974`), updated manuals and installation guides, and packed the verified `Qwen4-35B-A3B` models (`UD-IQ4_XS`, `UD-Q5_K_M`, `mmproj-BF16.gguf`, and both receipts).
- `offline_backup.py verify` passed for all **3,506** recorded files (0 errors).
- Cleaned up obsolete Strata MTP build intermediates (`5.68 GiB` on `C:`), stray root `launcher_app.py`, stale error logs/empty runtime archive dirs, build staging (`2.12 GiB` on `E:`), and updated `offline-backup-path.txt` pointers to `Marvin-Offline-Backup-1.25.0`.

## GitHub publication verification

- Published as latest release [`v1.25.0`](https://github.com/petrsajner/marvin/releases/tag/v1.25.0) on `2026-12-05T00:30:21Z`.
- Release tag target commit: `8900c405` (application build commit: `6dcb0c57`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.25.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.25.0` and matches `dist/release-1.25.0/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `129cdeecb874ffb9226c5e44d4c850ccdbfbd3f693f63ce8343990694ca18f65`).
- Removed local `dist/` staging directory after publication and verification.
