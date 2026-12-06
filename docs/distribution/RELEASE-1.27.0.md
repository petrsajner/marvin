# Release record: Marvin 1.27.0

7 December 2026. Adds built-in, always-on CPU associative cognitive memory (`memory/brain.ncm.sqlite3`) using the shared `bge-m3-Q8_0` sidecar (`0 MB VRAM`), fixes Research mode KV prefix cache eviction from the out-of-band `plan_research()` pre-call, and removes the sparse BasinKV profile on 24/32 GB+ Qwen4-35B-A3B GPUs.

## Highlights

- **Built-in, always-on CPU associative cognitive memory (`harness/cognitive_memory.py`):**
  - Runs automatically with zero switches or configuration on the CPU (`0 MB VRAM`, zero extra Python dependencies) via the shared `bge-m3-Q8_0` (`-dev none`) embeddings sidecar and persists atomically in a single portable file (`memory/brain.ncm.sqlite3`).
  - Sparse Hebbian + temporal + continuation + semantic associative graph (`O(E)` 2-hop Spreading Activation) with periodic CPU background consolidation ("Digital Sleep") that distills cross-session 2nd-order pattern hubs, resolves bi-temporal conflicts (`SUPERSEDES` + lateral inhibition) while filtering superseded bullets out of the active prompt without mutating markdown files on disk, and archives stale low-value STM chatter over time.
  - Resonance gating & KV prefix cache safety: recall is computed once per user turn (`new_task` / `resume_task` / `steer`), appended strictly append-only inside `[DYNAMIC TASK CONTEXT]` without mutating the system prompt or inner tool steps, and injects 0 tokens on unrelated queries. Deleting a chat immediately purges its memory nodes.
  - Zero-jargon UX: invisible in `Simple` settings mode; power-user inspection, consolidation, conflict resolution, and rebuild controls live under `Settings > Memory and skills` in `Advanced` mode.
  - Automatic setup: `EMBEDDINGS_BGE_M3` (`bge-m3-Q8_0.gguf`, 635 MB) is marked non-optional and automatically prepared during model setup and backfilled in the background for existing installations (with clean offline fallback).
- **Research mode KV prefix cache fix (`f59248cd`):**
  - Removed the out-of-band `plan_research()` pre-call in `Agent.step()`, which previously sent a separate 2-message prompt (`tools=None`) before every Research question and evicted the entire conversation KV cache on single-slot servers (`strata-poly`, `llama-server`, `infernix`). Research planning now happens natively inline with full conversation history and preserved KV cache reuse.
- **Qwen4-35B-A3B KV profile cleanup (`08f87ae1`):**
  - Removed the sparse BasinKV profile on 24 GB and 32 GB+ GPUs in favor of standard KV cache (`Q8 · 256k` / `F16 · 128k`).

## Validation

- Automated test suites: `tests/test_core.py` **365/365 OK**, full `unittest` suite across all non-GUI modules (including `test_cognitive_memory`, `test_prompt_performance`, `test_localization`, `test_version_sync`, `test_semantic_search`, `test_runtime_support`, `test_offline_backup`, `test_strata_backend`, `test_strata_runtime`, `test_memory_profiles`) **554/554 OK** (919/919 total).
- Production frontend (`tsc -b && vite build`) and both PDF manuals (`Marvin-Manual-EN.pdf`, `Marvin-Manual-CS.pdf`) rebuilt for `1.27.0`.
- Relocated Full runtime verification (`tests/check_full_runtime.py`): passed with system Python disabled, verifying private Python 3.12.9, locked packages, `llama.cpp` build `12974`, bundled PolyStrata `0.2.20-poly.10-hotfix`, bundled Strata `0.2.17`, and bundled Infernix `2026.11.20`.
- Local installation (`%LOCALAPPDATA%\QwenHarness`) upgraded via `Marvin-Setup-1.27.0-Full.exe /VERYSILENT /NORESTART` (`exit code 0`). Confirmed `APP_VERSION == "1.27.0"`, `version.txt == "1.27.0"`, `embeddings_ready == True`, all 10 installed models `model_ready == True`, 16 preserved user sessions, zero runtime/model problems across PolyStrata and Strata, active Research KV cache fix, and live `memory/brain.ncm.sqlite3` backfilled across all 16 sessions (148 nodes, 7 second-order hubs, 8 superseded facts, 644 edges, 0.29 MB RAM).

## Release Assets

Staged in `dist/release-1.27.0/` and recorded in `release-1.27.0.json` (application build commit `f59248cd`):

| File | Bytes | SHA-256 |
|---|---:|---|
| Marvin-Setup-Minimal.exe | 54,231,626 | `4af4800536aeda16fe2af823388b58e15fee354e793d25898a157c98802a7071` |
| Marvin-Setup-Full.exe | 2,006,242,114 | `b32e23d238f226e12cf5a0b2808cb677cc707166183de1a45af5f94d4221189f` |
| Marvin-Manual-EN.pdf | 233,939 | `33cf11c6e4ba7312f08205da5a15d0538d44f2cad8671f2e620fa6d9cab5b023` |
| Marvin-Manual-CS.pdf | 231,615 | `df5ac6e4e4103ab1a37525a52e345e657ead4114144b43e8f59e20c8897c5a1b` |
| Marvin-Workspace.jpg | 136,523 | `41bdec06fd93e28ab17c53167777f566c9fda995860d93a0781c58ac3055652b` |
| SHA256SUMS.txt | 445 | `823602ce9d35b6da7bcc2c6d9de36fc28f48c7b90fe4be74f2027f3bffcfdada` |

## Offline Package Refresh & Verification

`Marvin-Offline-Backup-1.26.0` was refreshed from the upgraded installation (`offline_backup.py refresh --runtime-root %LOCALAPPDATA%\QwenHarness --exclude-models strata/models/IQ2_XS,strata/packs/iq2_xs,strata/conversation-spill --quarantine build\backup-quarantine`) and renamed to `Marvin-Offline-Backup-1.27.0`:

- Replaced `Marvin-Setup-1.26.0-Full.exe` with `Marvin-Setup-1.27.0-Full.exe`, updated manuals and install guides, and retained all unchanged models (including `Embeddings/bge-m3-Q8_0.gguf`), engines, and the Python dependency archive.
- Updated `runtime/offline-backup-path.txt` pointers in both the source repository and `%LOCALAPPDATA%\QwenHarness` to `E:\QWEN local\Marvin-Offline-Backup-1.27.0`.
- `offline_backup.py verify` passed for all **6,831** recorded files (0 errors, `347,292,989,087` bytes).

## GitHub publication verification

- Published as latest release [`v1.27.0`](https://github.com/petrsajner/marvin/releases/tag/v1.27.0) on `2026-12-06T12:28:10Z`.
- Release tag target commit: `299de4f20` (application build commit: `f59248cd`).
- Verified all 6 uploaded GitHub release asset sizes and SHA-256 digests against `docs/distribution/release-1.27.0.json` — all 6 matched exactly.
- Verified `https://github.com/petrsajner/marvin/releases/latest/download/SHA256SUMS.txt` resolves to `v1.27.0` and matches `dist/release-1.27.0/SHA256SUMS.txt` byte-for-byte (`Marvin-Setup-Full.exe` SHA-256 `b32e23d238f226e12cf5a0b2808cb677cc707166183de1a45af5f94d4221189f`).
- Removed local `dist/` and `build/` staging directories after publication and verification.
