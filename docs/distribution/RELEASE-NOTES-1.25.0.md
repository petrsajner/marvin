## What's New in Marvin 1.25.0

Marvin 1.25.0 upgrades the bundled `llama.cpp` runtime to **`b12974`** (CUDA 13.5) and adds **Qwen4-35B-A3B** (`UD-IQ4_XS` and `UD-Q5_K_M`, Apache 2.0) — a next-generation hybrid Mixture-of-Experts model with native BF16 vision, lazy mmap Engram loading, and an embedded MTP speculative head reaching **193–204 tok/s** on stock `llama.cpp` across all NVIDIA GPUs.

- **Bundled `llama.cpp b12974` runtime (Windows CUDA 13.5):**
  - Supports the new `qwen4` hybrid GDN+MoE+Engram architecture, `--load-mode mmap --lazy-mode on`, and clean embedded MTP with zero post-image graph reallocations and zero private RSS leaks.
  - Regression verified on existing `Qwen3.8-27B` models + external MTP draft.
- **New built-in models: Qwen4-35B-A3B (`qwen4_q5` & `qwen4_iq4`, Unsloth Dynamic 2.0 GGUF):**
  - **`Qwen 4 35B · Q5_K_M` (`qwen4_q5`, 43.3 GB incl. vision, 32–96 GB GPUs):** fits **192k Q8 completely in 32 GB VRAM with GPU vision** (`29.20 GiB`, **160–163 tok/s**, 6,539 tok/s prefill), offers **256k Q8** via light 4-layer CPU offload (`28.15 GiB`, 128 tok/s, requires 32 GB+ RAM), plus **128k Q8 + embedded MTP** (`29.82 GiB`, **202 tok/s**) and a 64k recovery floor.
  - **`Qwen 4 35B · IQ4_XS` (`qwen4_iq4`, 32.9 GB incl. vision, 12–96 GB GPUs):** fits **256k / 192k Q8 + embedded MTP** (`193–204 tok/s`) and **F16 128k** on 32 GB GPUs; **256k (`--n-cpu-moe 6`) / 128k / 64k GPU vision** on 24 GB; **128k / 64k** on 16 GB (`75–78 tok/s`); and **128k / 64k / 32k** on 12 GB (`57–63 tok/s`, requires 32 GB+ RAM).
  - Both variants share one `mmproj-BF16.gguf` file with separate SHA-256 receipts, cap host prompt checkpoints cleanly (`--cache-ram 2048`), map UI `medium` reasoning effort to `high` for Qwen4's chat template, and use embedded MTP (`--spec-type draft-mtp --spec-draft-n-max 2`) without downloading an external draft file.
  - All 6 Phase 0 9-scenario `engine_eval` runs passed **9/9** (0 malformed tool calls, 3/3 near-ceiling needle retrievals, 0.50–0.58 s cached follow-ups at 184k–246k context).

## Downloads & Updating

- **`Marvin-Setup-Full.exe`**: complete self-contained installer — private Python 3.12, locked packages, validated `llama.cpp b12974` (CUDA 13.5), offline Strata `0.2.17`, offline Infernix `2026.11.20`, and offline WebView2. Only model weights are downloaded when not already on disk.
- **`Marvin-Setup-Minimal.exe`**: lightweight installer (requires separately installed 64-bit Python 3.12); downloads packages, `llama.cpp`, and missing selected weights automatically.
- Updating over an existing installation automatically replaces the old `llama.cpp b12359` runtime with `b12974` while keeping all conversations, projects, memories, skills, and downloaded models intact.
- See [SHA256SUMS.txt](https://github.com/petrsajner/marvin/releases/download/v1.25.0/SHA256SUMS.txt) and the updated English / Czech PDF manuals included in this release.
