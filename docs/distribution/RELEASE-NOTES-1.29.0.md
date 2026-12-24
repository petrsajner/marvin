## Marvin 1.29.0 — Mistral 5 Nano on Infernix `2026.12.21`

### Highlights

- **Mistral 5 Nano (`mistral5_infernix`, 95B total / 7B active MoE) on Infernix `windows-2026.12.21`:**
  - Single 58.6 GB two-file artifact (`wallawalla47/Mistral-5-Nano-95B-A7B-Infernix`) combining **native MXFP4 experts**, **FP8 (`dense8`) or unquantized BF16 (`exact`) dense weights**, **built-in Pixtral vision**, and **built-in MTP speculative decoding** — no separate drafter or vision projector required.
  - Supports **24 GB and 32 GB+ NVIDIA RTX 50-series (Blackwell)** GPUs with **64 GB+ system RAM** (plus derived 48 GB and 96 GB profiles), keeping full **256k Q8 KV cache** and hot experts on the GPU while streaming cold experts from RAM (`--expert-ram-layout exclusive`).
  - Offers both **`Q8 · 256k` (`dense8`, default)** for maximum speed and **`Q8 · 256k · BF16 dense` (`exact`)** on 32 GB+ cards from the exact same downloaded files, with automatic 256k → 128k context-only recovery preserving weight precision.
- **Full Always-Reasoning & Embedded-Vision Harness Support:**
  - Seamless support for Mistral 5's always-reasoning contract: `Auto` adjusts effort by work mode (`low` in Discussion/Writing, `high` in Research/Development/Computer), `Deep` maps to `max`, and `Off` / background summarization calls cleanly map to `reasoning_effort="low"` without HTTP 400 errors.
  - Runs Infernix with `--tolerant-tool-calls on` and `--reasoning-loop conclude`, raises client loop-guard ceilings per model while keeping verbatim-loop detection active, and fixes embedded-vision detection (`Config.has_vision()`) for image attachments and `view_document_page` across all Infernix models.
- **Retired `Qwen3.8-Flash-Next` & Smaller Full Installer:**
  - Retired `flash_next_strata`, `flash_next_strata_iq2`, and `flash_next_infernix` in favor of **Mistral 5 Nano** (Blackwell) and **Qwen4-35B-A3B** (Ampere+), with automatic `REPLACED_MODELS` migrations (`flash_next_infernix` → `mistral5_infernix`, `flash_next_strata` → `qwen4_q5`, `flash_next_strata_iq2` → `qwen4_iq4`).
  - Removed the retired `strata-offline` bundle from the Full installer payload and upgraded the bundled offline Infernix archive to `2026.12.21`.

### Measured Performance (RTX 5090 32 GB, 64 GB RAM, driver `610.88`)

- **`Mistral 5 Nano · Q8 · 256k` (`dense8`, 32 GB default):** **265.3 tok/s prose / 256.3 tok/s code** (69% MTP acceptance), **6,125 tok/s** 245K prefill (40.1 s, 3/3 needles), **0.145 s** warm follow-up (99.98% cached), **6.8 s** 8-step 46-tool chain (7/7 prefix cache hits), **29.49 GiB** peak VRAM delta, **38.35 GiB** RSS (**14.7 GiB** free RAM), **17 s** load.
- **`Mistral 5 Nano · Q8 · 256k · BF16 dense` (`exact`, 32 GB):** **204.9 tok/s prose / 193.4 tok/s code**, **4,004 tok/s** 245K prefill (61.2 s), **0.471 s** warm follow-up, **29.53 GiB** peak VRAM delta, **39.77 GiB** RSS (**13.4 GiB** free RAM).
- **`Mistral 5 Nano · Q8 · 256k` (`dense8`, 24 GB cap):** **165.6 tok/s prose / 184.3 tok/s code**, **5,916 tok/s** 245K prefill (41.5 s), **0.184 s** warm follow-up, **21.55 GiB** peak VRAM delta (zero VRAM spikes), **44.84 GiB** RSS (**9.5 GiB** free RAM).

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (~1.41 GiB: private Python 3.12, locked packages, `llama.cpp b12974`, preinstalled Seppia `0.8.2 cu134`, offline Infernix `2026.12.21`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (~52 MiB, requires 64-bit Python 3.12).
