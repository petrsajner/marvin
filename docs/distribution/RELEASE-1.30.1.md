# Release record: Marvin 1.30.1

31 December 2026. Patch release shipping the two Vividia / Vividia Pro integration refinements discovered during the live RTX 5090 evaluation (`b755f9921`): tighter read-only routing for free preflight/catalog calls and explicit guidance preventing redundant `view_image` calls on auto-attached visual outputs.

## Highlights

- **Refined Vividia read-only routing (`harness/vividia.py`):**
  - Classifies `generate(dryRun=true)` (strict boolean `True` only), `image_inpaint`, `image_outpaint`, and `image_upscale` with `action="list_models"`, and `image_relight` with `action="list_spheres"` under `vividia_read` (`Risk.SAFE`), preventing unnecessary confirmation prompts in supervised mode.
- **Avoids redundant `view_image` calls (`harness/tools/vividia.py`):**
  - Clarifies in tool descriptions and image-attachment notices that returned images (`media_look`, `paint_state(look=true)`, `library_get`, etc.) are already attached automatically for the next turn.
- **Live evaluation recorded:** [2026-12-31-vividia-qwen4-vs-mistral5-evaluation.md](../design/2026-12-31-vividia-qwen4-vs-mistral5-evaluation.md).

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, `unittest discover` suite **526/526 OK** (**891** total).
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.30.1`.
- Full release pipeline (`installer\release.bat`) succeeded (`exit code 0`), including relocated Full runtime verification (`tests/check_full_runtime.py`).
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.30.1-Full.exe /VERYSILENT /NORESTART` (`exit code 0`): `version.txt == 1.30.1` and live `.venv` assertions confirmed `APP_VERSION == "1.30.1"` and the updated `vividia.is_read_only_call` rules.

## Release Assets

Staged in `dist/release-1.30.1/` and recorded in `release-1.30.1.json` (application build commit `82a045f34`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,225,610 | `31df94d5ce5e2fcbab7a59d143e447692416fbae3018415e8a8cdda00f8bb998` |
| Marvin-Setup-Full.exe | 1,522,893,207 | `90d9789648a04ee914aab01e1e55f3e501bd8a19be07dbe16252e0496dedcc7e` |
| Marvin-Manual-EN.pdf | 236,829 | `22ae3ff1bc1359e97d547f1276e0b3419c224104868a4ee504b17a37b23744ea` |
| Marvin-Manual-CS.pdf | 233,540 | `cceec04e5a1342cc1ee9f8edf349ed88d889c2f6ec11c2a6fbfb41c18d020f75` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `37060561f7be5a455992faa15623c6042dee9003c6d3792a53e0395937c39595` |

## GitHub publication verification

- Published as latest release [`v1.30.1`](https://github.com/petrsajner/marvin/releases/tag/v1.30.1) on `2026-12-31T04:14:14Z`.
- Release tag target commit: `82a045f34` (on `main`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.30.1.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.30.1` and matches `dist/release-1.30.1/SHA256SUMS.txt` byte-for-byte (`445` bytes).
- Removed local `dist/` and `build/` staging directories after publication and verification.
- Note: the existing 235 GB offline backup folder (`Marvin-Offline-Backup-1.29.0`) was left untouched as agreed.
