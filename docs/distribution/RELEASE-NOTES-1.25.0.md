## Marvin 1.25.0 — Qwen4-35B-A3B

Added **Qwen4-35B-A3B** (`UD-IQ4_XS` and `UD-Q5_K_M`, native BF16 vision, embedded MTP) on bundled **`llama.cpp b12974`** (Windows CUDA 13.5).

### Supported hardware, KV profiles, and measured speed

*(Measured on RTX 5090 32 GB / 64 GB RAM; 12–24 GB placements measured via VRAM-matched `--n-cpu-moe` splits.)*

| GPU VRAM | Model | KV Cache & Context | Speed (Decode / Prefill) |
|---|---|---|---|
| **32 GB+** *(48/96 GB derived)* | **Qwen4-35B-A3B · Q5_K_M** (`43.3 GB`) | **Q8 · 192k** *(full VRAM + GPU vision)* | **160–163 / 6,539 tok/s** |
| **32 GB+** *(32 GB+ RAM)* | **Qwen4-35B-A3B · Q5_K_M** | **Q8 · 256k** *(`--n-cpu-moe 4`)* | **128 / 3,209 tok/s** |
| **32 GB+** | **Qwen4-35B-A3B · Q5_K_M** | **Q8 · 128k · MTP** / **128k** / **64k** | **202** *(MTP)* / **150–163 / 6,446–7,234 tok/s** |
| **32 GB+** *(48/96 GB derived)* | **Qwen4-35B-A3B · IQ4_XS** (`32.9 GB`) | **Q8 · 256k / 192k** *(+ MTP)*, **F16 · 128k** | **193–204** *(MTP)* / **154–168 / 6,260–6,985 tok/s** |
| **24 GB** | **Qwen4-35B-A3B · IQ4_XS** | **Q8 · 128k** *(CPU vision)* / **64k** *(GPU vision)* | **163–166 / 7,189–7,263 tok/s** |
| **24 GB** *(32 GB+ RAM)* | **Qwen4-35B-A3B · IQ4_XS** | **Q8 · 256k** *(`--n-cpu-moe 6`, GPU vision)* | **109 / 2,767 tok/s** |
| **16 GB** *(32 GB+ RAM)* | **Qwen4-35B-A3B · IQ4_XS** | **Q8 · 128k / 64k** *(`--n-cpu-moe 18`, CPU vision)* | **75–78 / 1,222–1,237 tok/s** |
| **12 GB** *(32 GB+ RAM)* | **Qwen4-35B-A3B · IQ4_XS** | **Q8 · 128k / 64k / 32k** *(`--n-cpu-moe 28/26`, CPU vision)* | **57–63 / 740–811 tok/s** |

Cached follow-up turns at 184k–246k context return in **0.50–0.58 s**. Both variants share one `mmproj-BF16.gguf` file and use the built-in MTP head without downloading an external draft model.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, offline Strata `0.2.17`, offline Infernix `2026.11.20`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
- Checksums: [SHA256SUMS.txt](https://github.com/petrsajner/marvin/releases/download/v1.25.0/SHA256SUMS.txt).
