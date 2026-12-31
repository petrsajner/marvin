# Release record: Marvin 1.30.0

31 December 2026. Upgrades the bundled Infernix runtime to **`windows-2026.12.29.1`**, adds local assistant discovery and request queuing for companion programs (`GET /api/assistant`, `--pending-timeout-ms 3600000`), introduces opt-in native **Vividia / Vividia Pro** integration (`Settings > Behavior`), and removes retired Strata/PolyStrata runtime code and obsolete release logs.

## Highlights

- **Infernix `windows-2026.12.29.1` (`harness/infernix_runtime.py`, `harness/model_catalog.py`):**
  - Updated pinned Windows archive and SHA-256 verification (`62c65d6f2a3c6960df9fc0fdbe5ab9170898f0367250766ec4eccf0386c4efbb`) for Mistral 5 Nano (`mistral5_infernix`) and Qwen3.8-27B NVFP4 (`qwen27b_infernix`), validated in [2026-12-30 evaluation](../design/2026-12-30-infernix-2026-12-29-evaluation.md).
- **Local assistant discovery and request queuing (`harness/assistant_info.py`, `harness/web_api.py`, `harness/infernix_backend.py`):**
  - Added `GET /api/assistant` (`marvin.assistant/1`) reporting the active model's OpenAI-compatible address, context size, vision support, and thinking/sampling presets so local tools (such as GoPrevis) can connect to the running server without duplicating engine config.
  - Increased Infernix `--pending-timeout-ms` to `3600000` (1 hour) so companion requests wait cleanly for their turn on the single GPU.
- **Opt-in local Vividia / Vividia Pro integration (`harness/vividia.py`, `harness/tools/vividia.py`, `frontend/src/components/Dialogs.tsx`):**
  - Dedicated first-party loopback client talking directly to Vividia's Streamable HTTP `/mcp` bridge (`bridge.json` + `/health`, parallel port scanning, optional detached auto-start, abortable requests via `abort_flag`, session recovery on HTTP 404 / `-32001`). Not a general MCP host or plugin framework.
  - Off by default under **Settings > Behavior** (`GET/POST /api/vividia`, Czech translations in `harness/locales/cs.json`). Exposes two KV-cache-safe fixed-schema tools across work modes when enabled: `vividia_read` (`Risk.SAFE`, also usable from `run_tool_script`) and `vividia_action` (`Risk.WRITE`), with on-demand `list_tools`/`tool_schema` discovery and automatic visual handoff into `ctx.pending_images`.
- **Cleanup:**
  - Removed retired Strata/PolyStrata runtime code, stale release logs, and obsolete files (`20d3439d4`).

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, `unittest discover` suite **526/526 OK** (**891** total, including `test_vividia`, `test_assistant_info`, `test_localization`, `test_version_sync`, `test_capabilities`, `test_openart`, `test_infernix_backend`, `test_seppia_backend`, and `test_runtime_support`).
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.30.0`.
- Full release pipeline (`installer\release.bat`) succeeded (`exit code 0`), including relocated Full runtime verification (`tests/check_full_runtime.py`).
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.30.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`): `version.txt == 1.30.0`, `runtime/infernix-offline/manifest.json` updated to `2026.12.29.1`, `harness/vividia.py`, `harness/tools/vividia.py`, `harness/assistant_info.py`, and `memory/brain.ncm.sqlite3` verified intact, and clean module imports confirmed inside the installed `.venv`.

## Release Assets

Staged in `dist/release-1.30.0/` and recorded in `release-1.30.0.json` (application build commit `edd9709fa`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,229,876 | `05200d226819c362f01bad36b707e4fabcdaab749e3b2648a676aa1c10ec6f1c` |
| Marvin-Setup-Full.exe | 1,522,892,475 | `a29098e1f8128ba11c16d3ac5655aae1e4b927ed408899d5bec9ad8675b561d5` |
| Marvin-Manual-EN.pdf | 236,829 | `4a80d818ca147df74c8d31523b6d7b53a88583e8604709877ef4e7aede228a98` |
| Marvin-Manual-CS.pdf | 233,541 | `c752053c1784a0e0f6d8f6a1d75476f9b2e64715079a509f0c29273dcb83a3ca` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `edf7100fcc7d793adb7e074f9749eb1773a38c86daacedfd9f828e00562daded` |

## GitHub publication verification

- Published as latest release [`v1.30.0`](https://github.com/petrsajner/marvin/releases/tag/v1.30.0) on `2026-12-31T03:06:44Z`.
- Release tag target commit: `edd9709fa` (on `main`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.30.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.30.0` and matches `dist/release-1.30.0/SHA256SUMS.txt` byte-for-byte (`445` bytes).
- Removed local `dist/` and `build/` staging directories after publication and verification.
- Note: the existing 235 GB offline backup folder (`Marvin-Offline-Backup-1.29.0`) was left untouched.
