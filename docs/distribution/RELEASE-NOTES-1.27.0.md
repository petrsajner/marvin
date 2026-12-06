## Marvin 1.27.0 — Built-in Associative Cognitive Memory (NCM)

### What's New

- **Built-in, always-on CPU associative cognitive memory (`memory/brain.ncm.sqlite3`):**
  - Works automatically out of the box with zero configuration or switches — runs strictly on the CPU (`0 MB VRAM`) via the shared `bge-m3-Q8_0` sidecar (`-dev none`) with zero extra Python dependencies.
  - **Cross-session & 2nd-order associative recall:** builds a sparse Hebbian + temporal + continuation + semantic graph (`O(E)` 2-hop Spreading Activation) and distills cross-session 2nd-order pattern hubs during periodic background consolidation ("Digital Sleep"), surfacing past lessons, bug fixes, and user preferences even when queries share no keywords.
  - **Bi-temporal conflict resolution (`SUPERSEDES` + lateral inhibition):** automatically detects when newer verified facts replace outdated rules or capabilities, redirects activation to the current truth, and filters superseded bullets out of the active prompt without altering the user's markdown files on disk.
  - **Resonance gating & KV prefix cache safety:** computes recall once per user turn (`new_task` / `steer`), appends recalled context strictly append-only via `[DYNAMIC TASK CONTEXT]` without mutating the system prompt or inner tool steps, and injects **0 tokens** on unrelated queries.
  - **Ebbinghaus / ACT-R retention & privacy-safe purging:** naturally archives stale low-value STM chatter over time while retaining substantive episodes and durable LTM rules; deleting a chat or project immediately purges its memory nodes.
  - **Zero-jargon UX:** completely invisible in `Simple` settings mode; power users can inspect learned patterns, restore replaced facts, audit borderline overlaps, or trigger consolidation/rebuild under `Settings → Memory and skills` in `Advanced` mode.
  - **Automatic setup:** `bge-m3-Q8_0` (635 MB) is now prepared automatically during model setup and seamlessly backfilled in the background for existing installations (with clean offline graceful degradation).
- **Research mode KV prefix cache fix:** removed the out-of-band `plan_research()` pre-call in `Agent.step()`, which previously sent a standalone 2-message prompt (`tools=None`) before every Research question and evicted the entire conversation KV cache on single-slot servers (`strata-poly`, `llama-server`, `infernix`). Research planning now happens natively inline with full conversation history and preserved KV cache reuse.
- **Qwen4-35B-A3B KV profile cleanup (`24/32 GB+` GPUs):** removed the sparse BasinKV profile on 24 GB and 32 GB+ cards in favor of standard KV cache (`Q8 · 256k` / `F16 · 128k`).

### Measured Highlights

- Grounded 25-case multi-session benchmark (Czech & English): **92–96% overall pass rate** (vs. 28–44% flat baseline), **100% direct recall**, **100% temporal conflict resolution**, **100% noise rejection (0 tokens)**, and **89–95% Hit@1**.
- 2-year / **10,283-node** stress test: **14.1 ms** incremental turn ingest, **160 ms** full consolidation, **17.1 ms** CPU recall (p50), **20.1 MB** vector RAM, **41.1 MB** portable single-file `.ncm.sqlite3` (**237 ms** cold load).

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, offline PolyStrata `0.2.20-poly.10-hotfix`, offline Strata `0.2.17`, offline Infernix `2026.11.20`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
- Checksums: [SHA256SUMS.txt](https://github.com/petrsajner/marvin/releases/download/v1.27.0/SHA256SUMS.txt).
