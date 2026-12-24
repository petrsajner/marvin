# Release record: Marvin 1.29.0

24 December 2026. Introduces **Mistral 5 Nano (`mistral5_infernix`, 95B-A7B MoE)** on **`Infernix windows-2026.12.21`** for 24 GB and 32 GB+ NVIDIA RTX 50-series (Blackwell) GPUs with 64 GB+ RAM, adds full always-reasoning and embedded-vision support across the harness, retires `Qwen3.8-Flash-Next` (`flash_next_strata`, `flash_next_strata_iq2`, `flash_next_infernix`) with automatic `REPLACED_MODELS` migrations, and removes `strata-offline` from the Full installer payload (shrinking `Marvin-Setup-Full.exe` from `1.72 GiB` to `1.41 GiB`).

## Highlights

- **Mistral 5 Nano (`mistral5_infernix`) on Infernix `windows-2026.12.21` (`harness/model_catalog.py`, `harness/measured_profiles.py`, `harness/infernix_backend.py`, `harness/infernix_runtime.py`):**
  - Single 58.6 GB two-file lossless artifact (`wallawalla47/Mistral-5-Nano-95B-A7B-Infernix`) combining native MXFP4 experts, FP8 (`dense8`) or unquantized BF16 (`exact`) dense weights, built-in Pixtral vision, and built-in MTP speculative decoding.
  - Measured on RTX 5090 (32 GB VRAM, 64 GB RAM, driver `610.88`; [evaluation record](../design/2026-12-24-mistral5-nano-evaluation.md)):
    - **32 GB `dense8` (`Q8 · 256k`, default):** **265.3 / 256.3 tok/s** decode (69% MTP acceptance), **6,125 tok/s** 245K prefill (40.1 s, 3/3 needles), **0.145 s** warm follow-up (99.98% cached), **6.8 s** 8-step 46-tool chain (7/7 prefix hits), **29.49 GiB** peak VRAM delta, **38.35 GiB** RSS (14.7 GiB free RAM).
    - **32 GB `exact` (`Q8 · 256k · BF16 dense`, same files):** **204.9 / 193.4 tok/s** decode, **4,004 tok/s** 245K prefill, **29.53 GiB** peak VRAM delta, **39.77 GiB** RSS (13.4 GiB free RAM).
    - **24 GB `dense8` (`Q8 · 256k`):** **165.6 / 184.3 tok/s** decode, **5,916 tok/s** 245K prefill (41.5 s), **0.184 s** warm follow-up, **21.55 GiB** peak VRAM delta (zero VRAM spikes), **44.84 GiB** RSS (9.5 GiB free RAM).
- **Always-reasoning & embedded-vision harness upgrades (`harness/llm.py`, `harness/servermgmt.py`, `harness/config.py`, `harness/application.py`, `harness/tools/document_edit.py`):**
  - Maps `thinking=False` / UI `Off` / background summarization calls to top-level `reasoning_effort="low"` for always-reasoning models, maps `xhigh -> max` and `medium -> high`, adapts `Auto` by work mode, and adds per-model `reasoning_loop_limits` plus `[THINK]...[/THINK]` fallback parsing.
  - Passes `--tolerant-tool-calls on`, `--weights`, `--reasoning-loop conclude`, and explicit `--vram-headroom-mib` caps on Infernix `2026.12.21`.
  - Adds `Config.has_vision()` so embedded-vision Infernix models work seamlessly with image uploads and `view_document_page`.
- **Flash-Next retirement & leaner Full installer:**
  - Removed `flash_next_strata`, `flash_next_strata_iq2`, and `flash_next_infernix` from built-in models (migrating saved preferences via `REPLACED_MODELS`: `flash_next_infernix -> mistral5_infernix`, `flash_next_strata -> qwen4_q5`, `flash_next_strata_iq2 -> qwen4_iq4`).
  - Dropped `strata-offline` from the Full payload and upgraded bundled offline Infernix to `2026.12.21`, reducing `Marvin-Setup-Full.exe` from `1.72 GiB` to **`1.41 GiB`** (`1,514,888,035` bytes).

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, full `unittest discover` suite **598/598 OK** (963 total, including `test_localization`, `test_version_sync`, `test_infernix_backend`, `test_memory_profiles`, `test_runtime_support`, `test_strata_backend`, `test_seppia_backend`).
- Live GPU end-to-end verification through Marvin's real `servermgmt`, `touch_check_model`, `LLMClient`, and `Agent` for both `mistral5_infernix` (`[touch-check OK]`, `thinking=False`, `xhigh -> max`, vision OCR, real coding agent `Status.FINAL`) and `qwen27b_infernix` regression on `Infernix 2026.12.21` (zero VRAM leak).
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.29.0`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled (`PATH=System32`), verifying private Python 3.12.9, locked packages, `llama.cpp` build `12974`, preinstalled Seppia `0.8.2` (`cu134`), and bundled offline Infernix `2026.12.21`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via final `Marvin-Setup-1.29.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`): `version.txt == 1.29.0`, stale `runtime/strata-offline` absent, `runtime/infernix-offline` updated to `2026.12.21`, all 9 built-in models + 5 auxiliary models `model_ready == True`, `memory/brain.ncm.sqlite3` preserved.

## Release Assets

Staged in `dist/release-1.29.0/` and recorded in `release-1.29.0.json` (application build commit `dc6794ba0`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,263,589 | `139a7a55bad672cc00e83b3172d5df74f26f2aed44abbf93fea6bb9522728191` |
| Marvin-Setup-Full.exe | 1,514,888,035 | `97a24baa0df88628d9fab85c932917476d71402cc5bc21f308e4687f5e2d2d18` |
| Marvin-Manual-EN.pdf | 234,154 | `e6a3723525d411f689f696ba01dea2ca535cf86d367a6ed28a4ae2fa7dd0b2fe` |
| Marvin-Manual-CS.pdf | 231,906 | `c8a8fe9ef8eff4f3eccd5c83e9265c0850a2f167993c41117068dcb8ba4b1932` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `ea94d5ff9efb40ced3a615f02c6de0f5c4a2bdc1f0ddc0d5cee43b32428c7097` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.28.0` was updated with `mistral5_infernix` (58.6 GiB) and `Infernix 2026.12.21`, pruned of all retired Flash-Next/Strata payloads, refreshed with `Marvin-Setup-1.29.0-Full.exe` and the `1.29.0` manuals/install guides, and renamed to `Marvin-Offline-Backup-1.29.0`:

- Updated `runtime/offline-backup-path.txt` pointers in both `E:\QWEN local` and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.29.0`.
- All **220** recorded files (`235,339,018,070` bytes / `219.18 GiB`) verified with `0` errors.

## GitHub publication verification

- Published as latest release [`v1.29.0`](https://github.com/petrsajner/marvin/releases/tag/v1.29.0) on `2026-12-24T10:17:00Z`.
- Release tag target commit: `dc6794ba0` (on `main`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.29.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.29.0` and matches `dist/release-1.29.0/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `97a24baa0df88628d9fab85c932917476d71402cc5bc21f308e4687f5e2d2d18`).
- Removed local `dist/` and `build/` staging directories after publication and verification.
