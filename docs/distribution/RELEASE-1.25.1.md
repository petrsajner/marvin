# Release record: Marvin 1.25.1

5 December 2026. Patch release on top of `1.25.0` fixing `Saving settings: failed` when switching KV cache profiles or toggling speculative decoding (MTP) on upgraded installations carrying retired model keys in `workspace-settings.json`.

## Highlights

- **Root cause fixed across backend startup, settings API, and workspace UI:**
  - `harness/application.py`: `ApplicationService.__init__` now prunes retired models (`ornith_q5`, `nemotron_q4`, `nemotron_q5`, `flash_next_q3`) and obsolete KV profile IDs from `preferences["kv_cache_modes"]` on startup while preserving all valid selections.
  - `frontend/src/components/Dialogs.tsx` & `frontend/src/App.tsx`: KV cache dropdown, MTP toggle, and "Turn MTP back on" notice now send only `{ kv_cache_modes: { [model]: profile } }` instead of spreading the entire `kv_cache_modes` dictionary back into `PATCH /api/settings`.
  - `harness/web_api.py`: `PATCH /api/settings` ignores retired `REPLACED_MODELS` keys when paired with a valid `kv_cache_modes` selection (protecting already-open browser tabs across upgrades), while continuing to reject unknown models, invalid profiles, or retired-only payloads with HTTP 400.
- **Carries forward all `1.25.0` runtimes and models unchanged:** bundled `llama.cpp b12974` (Windows CUDA 13.5), `Qwen4-35B-A3B` (`UD-IQ4_XS` & `UD-Q5_K_M`), Strata `0.2.17`, Infernix `2026.11.20`, private Python 3.12, locked packages, and offline WebView2.

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, targeted release suites (`test_localization`, `test_version_sync`, `test_memory_profiles` incl. 2 new regression tests, `test_workspace`, `test_server_launch`, `test_harness_upgrades`) **145/145 OK**, full `unittest discover` **558/559 OK** (only `RealDesktopTests.test_the_open_windows_are_described_completely` skipped/failed in non-interactive subshell session).
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.25.1`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled, verifying private Python 3.12, locked packages, `llama.cpp` build `12974`, bundled Strata `0.2.17`, and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.25.1-Full.exe /VERYSILENT /NORESTART` (`exit code 0`). Confirmed `APP_VERSION == "1.25.1"`, `runtime_build == 12974`, updated `ui_dist/assets/index-BZYw3GE9.js`, automatic pruning of all 4 retired keys from the live `workspace-settings.json`, HTTP `200` on switching `qwen4_q5` across `q8_0_128k`, `q8_0_128k_mtp`, `q8_0_256k`, and `q8_0`, and all 10 installed models `model_ready == True`.

## Release Assets

Staged in `dist/release-1.25.1/` and recorded in `release-1.25.1.json` (application build commit `e249ce6e`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,200,758 | `37380bc3d342e91c7c88f160adafe2e7067513c244a1eae8eff955f67fd98ed7` |
| Marvin-Setup-Full.exe | 1,862,425,625 | `6816f5ddbe713d2a9bf627446a2608ff0c5bdd8dc1c70b2e58b555c8ce931a64` |
| Marvin-Manual-EN.pdf | 233,094 | `fa2bf9e437ebf1c78ddcdf8a2f2d7e10d7182fbbec3d877a42b1fa837620e8e1` |
| Marvin-Manual-CS.pdf | 230,423 | `4e2210446633280f2b36f99788ce6f724d34babf5a49c420eeb022abb853ef09` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `cbe46ac4d194e54ad8a554f1e19b03cb1df436cb2ec22a3678758c5746a296eb` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.25.0` was refreshed from the upgraded installation (`offline_backup.py refresh --runtime-root %LOCALAPPDATA%\QwenHarness --exclude-models strata/models/IQ2_XS,strata/packs/iq2_xs,strata/conversation-spill --quarantine build\backup-quarantine`) and automatically renamed to `Marvin-Offline-Backup-1.25.1`:

- Replaced `Marvin-Setup-1.25.0-Full.exe` with `Marvin-Setup-1.25.1-Full.exe`, updated `Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`, `INSTALL-EN.md`, and `INSTALL-CS.md`, and retained all unchanged models, engines, and the Python dependency archive.
- Updated `runtime/offline-backup-path.txt` pointers in both the source repository and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.25.1`.
- `offline_backup.py verify` passed for all **3,506** recorded files (0 errors, `346,098,339,069` bytes).

## GitHub publication verification

- Published as latest release [`v1.25.1`](https://github.com/petrsajner/marvin/releases/tag/v1.25.1) on `2026-12-05T11:09:43Z`.
- Release tag target commit: `7825e8f8` (application build commit: `e249ce6e`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.25.1.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.25.1` and matches `dist/release-1.25.1/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `6816f5ddbe713d2a9bf627446a2608ff0c5bdd8dc1c70b2e58b555c8ce931a64`).
- Removed local `dist/` and `build/` staging directories after publication and verification.

