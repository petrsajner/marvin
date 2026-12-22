## Marvin 1.28.0 — Seppia Engine for Qwen4-35B-A3B & Self-Authoring Skills / Tool Sandbox

### What's New

- **Seppia `v0.8.2` (`cu134`) C++/CUDA engine for `Qwen4-35B-A3B` (`qwen4_iq4` & `qwen4_q5`):**
  - Replaces PolyStrata for Qwen4-35B-A3B on NVIDIA RTX 30/40/50 GPUs (Ampere+, driver 580+), reusing all existing GGUF weights, `mmproj-BF16.gguf`, and the 790 MB `DFlash2` drafter without re-downloading.
  - Shares Marvin's existing CUDA 13 DLLs (`cublasLt64_13.dll`, `cudart64_13.dll`) from `runtime/llama/` with zero DLL duplication (falling back to bundled DLLs if `runtime/llama/` is absent).
  - **Exact KV cache everywhere (zero lossy BasinKV / NVFP4):** automatic RAM-tier placement (`32 / 48 / 64 GB RAM`) respects Windows' 50% host-RAM pin cap while preserving full zero-copy UVA CUDA-graph speed wherever RAM allows.
  - **New hardware tiers unlocked:** **`UD-Q5_K_M` 256k** now runs on **24 GB GPUs** (`~359 / 514 tok/s`), **`UD-IQ4_XS`** gets **full 256k exact `int8` + dynamic GPU vision on 16 GB GPUs** (`200–374 tok/s` prose, `243–415 tok/s` code), and **128k/64k exact `int8` + DFlash2 + dynamic GPU vision on 12 GB GPUs**.
- **Self-authoring Skills (`manage_skill`, `SkillGuard`) & Skills Studio UI:**
  - Agents can create, patch, and clone user/project skills after passing static safety checks (`SkillGuard`); Settings adds a full Skills Studio editor, filter, and importer.
- **Sandboxed read-only tool scripting (`run_tool_script`) & large-output spillover (`read_tool_output`):**
  - Agents can run short Python aggregation scripts over read-only tools via an isolated RPC sandbox without flooding the context window, and read paginated slices of oversized tool outputs on demand.
- **One-time deterministic model `touch_check_model` & tolerant argument coercion:**
  - Verifies newly installed or updated models/engines with one deterministic completion before marking ready, and tolerates minor LLM argument formatting slips.

### Measured Highlights (RTX 5090 32 GB, 64 GB RAM, driver `610.88`)

- **`Qwen4-35B-A3B · UD-IQ4_XS` (`256k int8`, `cu134`, shared DLLs):** **446.0 tok/s prose / 862.5 tok/s code**, **28,509 tok/s prefill** (248,718 tokens in **8.69 s**, **3/3 needles**, **68 ms** follow-up / **41 ms TTFT**), **14.7 GiB** steady RSS. Optional **`BF16 · 256k`**: **446.4 / 858.7 tok/s** (**24,208 tok/s** prefill, **14.6 GiB** RSS).
- **`Qwen4-35B-A3B · UD-Q5_K_M` (`256k int8`, `cu134`, shared DLLs):** **387.1–402.1 tok/s prose / 788.8–795.9 tok/s code**, **21,883 tok/s prefill** (247,772 tokens in **11.24 s**, **3/3 needles**, **92 ms** follow-up), **16.3 GiB** steady RSS.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (~1.72 GiB: private Python 3.12, locked packages, `llama.cpp b12974`, preinstalled Seppia `0.8.2 cu134`, deduplicated offline Strata `0.2.17`, offline Infernix `2026.11.20`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (~52 MiB, requires 64-bit Python 3.12).
