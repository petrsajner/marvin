## Marvin 1.26.0 — Qwen4-35B-A3B on PolyStrata + DFlash2 & Anti-Overthinking

### What's New

- **Qwen4-35B-A3B migrated to PolyStrata (`v0.2.20-poly.10-hotfix`) + DFlash2 (`790 MB`):**
  - Reuses existing `Qwen4-35B-A3B` GGUFs (`UD-IQ4_XS`, `UD-Q5_K_M`, `mmproj-BF16.gguf`) and `runtime/llama` CUDA 13 DLLs with zero duplication. Classic Strata `0.2.17` stays untouched for Flash-Next.
  - Runs with `--vram-pool --vram-reserve-mib 1100` for flat Windows VRAM usage and zero RAM growth across multi-turn sessions.

| Model | GPU | KV & Drafter | Context | Decode (Prose / Code) | Long Prefill | Cached Follow-up |
|---|---|---|---|---:|---:|---:|
| **Qwen4-35B-A3B · Q5_K_M** | 32–96 GB | Q8 + DFlash2 | **256k** *(192k / 128k / BasinKV 256k)* | **261 / 345 tok/s** | 4,111 tok/s | 0.50 s |
| **Qwen4-35B-A3B · IQ4_XS** | 32–96 GB | Q8 / F16 + DFlash2 | **256k** *(F16: 283 / 343 tok/s)* | **263 / 366 tok/s** | 4,766 tok/s | 0.24 s |
| **Qwen4-35B-A3B · IQ4_XS** | 24 GB | Q8 + DFlash2 (GPU vision) | **256k** / 128k | **252 / 313 tok/s** | 7,038 tok/s | — |
| **Qwen4-35B-A3B · IQ4_XS** | 16 GB *(32 GB+ RAM)* | Q8 / BasinKV + DFlash2 | **128k** / 256k BasinKV | **157 / 183 tok/s** | 4,140 tok/s | — |
| **Qwen4-35B-A3B · IQ4_XS** | 12 GB *(32 GB+ RAM)* | Q8 + MTP / BasinKV + DFlash2 | **128k** / 256k BasinKV | **139 / 127 tok/s** | 4,528 tok/s | — |

- **3-layer Qwen4 overthinking fix (without breaking KV prefix cache):**
  - **Mode-adaptive `Thinking: Auto` (new default):** uses `low` in **Discussion** and **Writing** and `high` in **Research**, **Development**, and **Computer** on Qwen4, while preserving `xhigh` on Qwen 3.8, Bonsai 2.5, and Flash-Next. Manual selections (`Deep` / `Balanced` / `Light` / `None`) always override.
  - **Server-side loop recovery & explicit sampling:** enables `reasoning_loop_recovery: "recover"` in PolyStrata while keeping `preserve_thinking=true` intact for 0.24–0.50 s cached follow-ups.
  - **Effort-aware `ReasoningLoopGuard`:** adds non-verbatim self-doubt circling and soft length ceilings for `low` and `medium`/`high` while keeping explicit `xhigh` unconstrained except for exact 4× verbatim loops.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, offline PolyStrata `0.2.20-poly.10-hotfix`, offline Strata `0.2.17`, offline Infernix `2026.11.20`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
- Checksums: [SHA256SUMS.txt](https://github.com/petrsajner/marvin/releases/download/v1.26.0/SHA256SUMS.txt).
