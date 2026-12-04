# Qwen4-35B-A3B Evaluation and Integration (2026-12-04)

## Summary and Decision

We evaluated **Qwen4-35B-A3B** (`unsloth/Qwen4-35B-A3B-GGUF`, Apache 2.0, pinned revision `85a51187d937d87d799be9a10fa30732ee31432c`) on **stock `llama.cpp b12974`** (Windows CUDA 13.5 x64) on the owner's machine (RTX 5090 32 GB VRAM, 64 GB RAM, Intel Core Ultra 20-core CPU).

Raw measurements live in [2026-12-04-qwen4-35b-phase0.json](measurements/2026-12-04-qwen4-35b-phase0.json).

**Adopted:**

1. **Bump shipped `llama.cpp` runtime** from `b12359` to **`b12974`** (required for `qwen4` / hybrid GDN+MoE+Engram support, `--load-mode mmap --lazy-mode on`, and embedded MTP stability; regression smoke-tested on existing `Qwen3.8-27B-UD-Q5_K_M` + external MTP draft at 108.5 tok/s, 32/52 draft acceptance).
2. **Add `qwen4_iq4` (`UD-IQ4_XS`, 32.9 GB total)** covering **12, 16, 24, 32, 48, and 96 GB GPUs** — full VRAM on 32 GB up to 256k Q8 with embedded MTP (193–204 tok/s), full VRAM up to 128k on 24 GB (163 tok/s) plus 256k with `--n-cpu-moe 6` (109 tok/s), and `--n-cpu-moe` offload profiles on 16 GB (128k/64k, ~75–78 tok/s) and 12 GB (128k/64k/32k, ~57–63 tok/s).
3. **Add `qwen4_q5` (`UD-Q5_K_M`, 43.3 GB total)** for **32, 48, and 96 GB GPUs** — fits **192k Q8 completely in 32 GB VRAM with GPU vision** (`29.20 GiB` delta, 160–163 tok/s decode, 6,539 tok/s prefill), offers **256k Q8 via `--n-cpu-moe 4`** (`28.15 GiB` delta, peak `29,907 MiB`, 127.7 tok/s), plus **128k Q8 + embedded MTP** (`29.82 GiB`, 201.9 tok/s) and **64k Q8** recovery floor (`27.11 GiB`).
4. **Skip `UD-Q6_K` (51.8 GB total):** cannot fit 192k full-VRAM with GPU vision on 32 GB (requires CPU vision or `--n-cpu-moe 4` at 118 tok/s, and 256k requires `--n-cpu-moe 6` at 101 tok/s), while matching `UD-Q5_K_M` on head-to-head coding, reasoning, and Czech quality probes. `UD-Q5_K_M` wins decisively on 32 GB VRAM.

---

## Architecture and Mandatory Launch Flags

Qwen4-35B-A3B is a hybrid MoE architecture (~35B total parameters, ~3B active per token, 40 transformer blocks alternating GDN linear attention and sparse MoE) paired with:

- **Shard 2 (`per_layer_token_embd`, Engram n-gram table):** 11.52 GB (`UD-IQ4_XS`) or 15.36 GB (`UD-Q5_K_M`). Must stay off VRAM via `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU`, so Windows streams only active n-gram rows lazily through host memory while VRAM holds active experts, dense attention, and KV cache.
- **Embedded MTP head (`blk.40`):** baked into every Unsloth GGUF shard 1. Enabled via `--spec-type draft-mtp --spec-draft-n-max 2` with **no external `--spec-draft-model` file**. `harness/servermgmt.py` branches on `"embedded_mtp": True` so Qwen4 MTP profiles reuse Marvin's existing `speculative: "mtp"` UI badge, toggle, and drop-draft-first recovery ladder without touching `QWEN27B_MTP_DRAFT`.
- **Bounded host prompt cache (`--cache-ram 2048`):** GDN recurrent state checkpoints add ~192–208 MiB per turn to `llama-server`'s default 8,192 MiB RAM cache. Verified across 10 consecutive turns:
  - `--cache-ram 0` (plain and embedded MTP): **+0 MiB** private memory growth across turns 3–10 (confirming upstream leak issue `#31392` is fixed in `b12974`).
  - `--cache-ram 2048`: plateaus cleanly at **+1.45 GiB** over 10 turns while preserving instant cached follow-ups (`0.50–0.58 s` at 184k–246k context).
- **Post-image MTP stability:** verified **0 graph reallocations** after multimodal image turns with embedded MTP enabled (confirming upstream issue `#31302` is clean on `b12974`).
- **Chat template reasoning effort (`medium -> high`):** `Qwen4-35B-A3B.jinja` strictly allows `('xhigh', 'high', 'low', 'off')` and raises a Jinja HTTP 500 exception on `"medium"`. `harness/llm.py` now maps `"medium"` → `"high"` when a model omits `"medium"` and supports `"high"` (`"reasoning_efforts": ["xhigh", "high", "low"]`).

---

## Phase 0 Full Evaluation (`scripts/engine_eval.py`, 9/9 Scenarios)

All 6 isolated 9-scenario runs passed **9/9 (`rc=0`)** with **0 malformed tool calls**, **3/3 long-context needle retrievals**, and **0 graph reallocations**:

| Configuration | Context | Load | Prose / Code Decode | Vision OCR | Tool Calls (8) | Agent e2e | Long Prefill (Follow-up) | Peak VRAM | Min Free RAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **UD-IQ4_XS (plain)** | 256k | 14.5 s | 140.2 / 155.2 tok/s | 0.505 s | 8/8 (0.24 s) | 8.79 s (7 reqs) | 6,484 tok/s (0.58 s) | 28,960 MiB (`24.77 GiB` Δ) | 20.1 GiB |
| **UD-IQ4_XS + MTP** | 256k | 11.7 s | **161.5 / 191.3 tok/s** *(53%/75% draft)* | 0.551 s | 8/8 (0.26 s) | 12.01 s | 5,636 tok/s (0.52 s) | 30,012 MiB (`26.15 GiB` Δ) | 18.4 GiB |
| **UD-Q5_K_M (full VRAM)** | 192k | 12.8 s | **160.3 / 163.2 tok/s** | **0.497 s** | 8/8 (0.25 s) | 14.20 s | **6,539 tok/s (0.50 s)** | 31,236 MiB (`29.20 GiB` Δ) | 22.1 GiB |
| **UD-Q5_K_M (`--n-cpu-moe 2`)** | 256k | 12.8 s | 139.2 / 142.6 tok/s | 0.668 s | 8/8 (0.38 s) | 13.47 s | 3,842 tok/s (0.57 s) | 32,010 MiB *(tight -> shipped `ncmoe 4`)* | 20.0 GiB |
| *UD-Q6_K (CPU vis, not shipped)* | 128k | 15.8 s | 147.0 / 150.1 tok/s | 0.720 s | 8/8 (0.26 s) | 15.63 s | 6,174 tok/s (0.52 s) | 30,721 MiB (`28.85 GiB` Δ) | 19.6 GiB |
| *UD-Q6_K (`--n-cpu-moe 6`, not shipped)* | 256k | 13.7 s | 95.3 / 100.8 tok/s | 0.678 s | 8/8 (0.43 s) | 19.60 s | 2,066 tok/s (0.58 s) | 30,774 MiB (`28.80 GiB` Δ) | 19.5 GiB |

---

## Offload Strategy: `--n-cpu-moe` vs `-cmoe --moe-cache-mib`

Direct testing on `b12974` showed that static layer splitting (`--n-cpu-moe N`) beats dynamic expert caching (`-cmoe --moe-cache-mib M`) decisively across every card class:

| Card Class | Strategy | Measured VRAM Δ | Decode | Prefill |
|---|---|---:|---:|---:|
| **24 GB (256k, GPU vis)** | **`--n-cpu-moe 6`** | **22.037 GiB** | **109.2 tok/s** | **2,767 tok/s** |
| 24 GB (256k, GPU vis) | `-cmoe --moe-cache-mib 14336` | 22.012 GiB | 69.7 tok/s | 1,008 tok/s |
| **16 GB (128k, CPU vis)** | **`--n-cpu-moe 18`** | **13.810 GiB** | **75.2 tok/s** | **1,222 tok/s** |
| 16 GB (128k, CPU vis) | `-cmoe --moe-cache-mib 8192` | 13.040 GiB | 60.5 tok/s | 626 tok/s |
| **12 GB (64k, CPU vis)** | **`--n-cpu-moe 26`** | **9.443 GiB** | **56.7 tok/s** | **767 tok/s** |
| 12 GB (64k, CPU vis) | `-cmoe --moe-cache-mib 5120` | 8.814 GiB | 53.8 tok/s | 564 tok/s |

`-cmoe` runs all 40 MoE layers on CPU during prompt prefill, cutting prefill by 1.5–2.7×. Furthermore, pairing embedded MTP with `--n-cpu-moe` collapsed decode speed (`q6_ncmoe8_256k_gpuv_mtp` dropped to 26.4 tok/s) because draft verification runs multiple tokens through CPU MoE layers. Therefore, Marvin ships `--n-cpu-moe` for offload profiles and restricts embedded MTP strictly to full-VRAM profiles.

---

## Shipped Measured Profiles (`qwen4-35b-profiles-2026-12-04`)

### `qwen4_iq4` (`UD-IQ4_XS`)

| GPU Class | Profile | Context | Placement | Min RAM | Measured VRAM Δ | Decode / Prefill |
|---|---|---:|---|---:|---:|---:|
| 32 GB | `q8_0` *(default)* | 256k | Full GPU + GPU vision | — | 24.769 GiB | 154.2 / 6,924 tok/s |
| 32 GB | `q8_0_mtp` | 256k | Full GPU + GPU vision + MTP | — | 26.153 GiB | 193.2 / 6,351 tok/s |
| 32 GB | `q8_0_192k` | 192k | Full GPU + GPU vision | — | 23.220 GiB | 158.7 / 6,260 tok/s |
| 32 GB | `q8_0_192k_mtp` | 192k | Full GPU + GPU vision + MTP | — | 24.877 GiB | 204.2 / 6,587 tok/s |
| 32 GB | `f16_128k` | 128k | Full GPU + GPU vision (F16 KV) | — | 23.217 GiB | 167.8 / 6,985 tok/s |
| 24 GB | `q8_0_256k_g24` | 256k | `--n-cpu-moe 6` + GPU vision | 32 GB | 22.037 GiB | 109.2 / 2,767 tok/s |
| 24 GB | `q8_0_128k_g24` | 128k | Full GPU + CPU vision | — | 21.120 GiB | 163.1 / 7,189 tok/s |
| 24 GB | `q8_0_64k_vision_g24` | 64k | Full GPU + GPU vision | — | 20.973 GiB | 166.0 / 7,263 tok/s |
| 16 GB | `q8_0_128k_g16` | 128k | `--n-cpu-moe 18` + CPU vision | 32 GB | 13.810 GiB | 75.2 / 1,222 tok/s |
| 16 GB | `q8_0_64k_g16` | 64k | `--n-cpu-moe 18` + CPU vision | 32 GB | 12.745 GiB | 77.8 / 1,237 tok/s |
| 12 GB | `q8_0_128k_g12` | 128k | `--n-cpu-moe 28` + CPU vision | 32 GB | 9.816 GiB | 59.4 / 740 tok/s |
| 12 GB | `q8_0_64k_g12` | 64k | `--n-cpu-moe 26` + CPU vision | 32 GB | 9.443 GiB | 56.7 / 767 tok/s |
| 12 GB | `q8_0_32k_g12` | 32k | `--n-cpu-moe 26` + CPU vision | 32 GB | 9.008 GiB | 62.9 / 811 tok/s |
| 48 / 96 GB | *(derived)* | 256k / 192k (+ MTP), F16 256k / 128k | Full GPU + GPU vision | — | 23.2–29.4 GiB | — |

### `qwen4_q5` (`UD-Q5_K_M`)

| GPU Class | Profile | Context | Placement | Min RAM | Measured VRAM Δ | Decode / Prefill |
|---|---|---:|---|---:|---:|---:|
| 32 GB | `q8_0` *(default)* | 192k | Full GPU + GPU vision | — | 29.200 GiB | 160.3 / 6,539 tok/s |
| 32 GB | `q8_0_256k` | 256k | `--n-cpu-moe 4` + GPU vision | 32 GB | 28.146 GiB | 127.7 / 3,209 tok/s |
| 32 GB | `q8_0_128k` | 128k | Full GPU + GPU vision | — | 28.204 GiB | 162.5 / 7,234 tok/s |
| 32 GB | `q8_0_128k_mtp` | 128k | Full GPU + GPU vision + MTP | — | 29.819 GiB | 201.9 / 6,446 tok/s |
| 32 GB | `q8_0_64k` | 64k | Full GPU + GPU vision | — | 27.105 GiB | 149.9 / 7,223 tok/s |
| 48 / 96 GB | *(derived)* | 256k / 192k (+ MTP), F16 256k / 128k | Full GPU + GPU vision | — | 29.2–35.1 GiB | — |

On 32 GB, `--n-cpu-moe 4` was chosen over `--n-cpu-moe 2` for `q8_0_256k` because `--n-cpu-moe 2` peaked at `32,010 MiB` during `stop_prefill` (dangerously close to desktop overflow), whereas `--n-cpu-moe 4` peaked at `29,907 MiB` (`28.146 GiB` delta), leaving ~2.7 GiB headroom for Windows desktop compositing.
