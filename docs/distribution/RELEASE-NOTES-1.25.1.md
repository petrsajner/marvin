## Marvin 1.25.1 — KV Cache Profile Fix + Qwen4-35B-A3B

Patch release on top of **1.25.0** (`Qwen4-35B-A3B` + bundled `llama.cpp b12974`).

### Fixed in 1.25.1

- **KV cache profile & MTP switching on upgraded installations:** installations upgraded from earlier releases retained retired model keys (`ornith_q5`, `nemotron_q4`, `nemotron_q5`, `flash_next_q3`) inside `workspace-settings.json` under `kv_cache_modes`. Changing the KV cache profile or toggling MTP spread the entire dictionary into `PATCH /api/settings`, causing the server to reject the update with `Unknown KV profile` (`Saving settings: failed`).
  - `ApplicationService` now prunes retired models and obsolete KV profile IDs from `kv_cache_modes` on startup.
  - The workspace frontend now sends only the changed model's entry in `PATCH /api/settings` instead of re-sending the entire `kv_cache_modes` dictionary.
  - `PATCH /api/settings` now ignores retired `REPLACED_MODELS` keys when paired with a valid selection (protecting open browser tabs across upgrades) while still rejecting genuinely unknown models or profiles.

### Included from 1.25.0 — Qwen4-35B-A3B on `llama.cpp b12974`

- **Bundled `llama.cpp b12974` runtime (Windows CUDA 13.5)** with `Qwen4-35B-A3B` (`UD-IQ4_XS` and `UD-Q5_K_M`, native BF16 vision, embedded MTP, lazy mmap Engram loading, bounded `--cache-ram 2048`).
- Measured 12–32 GB GPU profiles (48/96 GB derived): **160–163 tok/s** decode on `Q5_K_M` 192k Q8 (full 32 GB VRAM + GPU vision), **202 tok/s** with embedded MTP at 128k, and **193–204 tok/s** on `IQ4_XS` 192k–256k Q8 + embedded MTP.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, offline Strata `0.2.17`, offline Infernix `2026.11.20`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
- Checksums: [SHA256SUMS.txt](https://github.com/petrsajner/marvin/releases/download/v1.25.1/SHA256SUMS.txt).
