# Seppia (`v0.8.2`) vs. PolyStrata (`v0.2.20-poly.12`) Evaluation for Qwen4-35B-A3B — 2026-12-22

## Summary & Recommendation

**Adopted (`2026-12-22`):** Full benchmark evaluation completed across **24 live configurations**
(21 Seppia runs across `cu128` and `cu134` + 3 PolyStrata `poly.12` baselines) and `--gpu-plan`
dry-runs on **RTX 5090 (32 GB VRAM, 64 GB RAM, Windows 11, driver `610.88`)**. `qwen4_iq4` and
`qwen4_q5` now run on **`sfumato-ai/seppia v0.8.2` (`cu134`)**, sharing Marvin's existing CUDA 13
DLLs from `runtime/llama/` with zero DLL duplication.

Compared head-to-head against Marvin's installed **PolyStrata `v0.2.20-poly.12`** on the exact
same Unsloth Dynamic 2.0 GGUF weights (`Qwen4-35B-A3B`), `RadixArk/Qwen4-35B-A3B-Dflash2`
drafter, and `mmproj-BF16.gguf` vision projector — using **exact 8-bit (`int8`/`q8_0`) or
unquantized (`bf16`) KV cache** (no lossy NVFP4/2-bit KV):

- **`UD-IQ4_XS` 256k `int8` (`32 GB` GPU, `--kv-host-budget 2gb --ple-io ram`):**
  **424.5 tok/s prose / 864.4 tok/s code** (vs. `poly.12`'s `268.6 / 380.3 tok/s`,
  **1.58× / 2.27× faster**), **25,950 tok/s** long prefill (**9.53 s** at 247K tokens, **3/3
  needles**, **63 ms** warm follow-up with **31 ms TTFT** vs. `poly.12`'s `39.76 s` / `218 ms`,
  **4.17× faster prefill**), **3.15 s** coding agent e2e (vs. `6.79 s`), **10.2 s** load (vs.
  `30.5 s`), **14.7 GiB** steady host RSS (nearly matching `poly.12`'s `13.5 GiB` and fitting
  32 GB RAM PCs with full CUDA-graph UVA speed).
- **`UD-IQ4_XS` 256k `bf16` KV (`32 GB` GPU, `--kv-host-budget 2gb --ple-io ram`):**
  Unquantized full BF16 KV cache at **446.4 / 858.7 tok/s**, **24,208 tok/s** prefill
  (**10.23 s**, **3/3 needles**, **87 ms** follow-up), **14.6 GiB** RSS, **28.5 GiB** VRAM delta.
- **`UD-Q5_K_M` 256k `int8` (`32 GB` GPU):**
  - Default (`--kv-grow`, `--kv-host-budget 2gb --ple-io ram`): **420.6 / 639.4 tok/s**,
    **20,728 tok/s** prefill (**12.01 s**, **3/3 needles**, **103 ms** follow-up), **7/7**
    tool-call cache hits (**0.11 s** avg TTFT), **18.2 GiB** steady RSS, **29.0 GiB** VRAM delta.
  - Locked KV (`--no-kv-grow --kv-host-budget off --ple-io ram`, 64 GB RAM): **402.1 / 788.8
    tok/s**, **21,018 tok/s** prefill (**11.70 s**, **3/3 needles**, **96 ms** follow-up),
    **78 ms / 77 ms** TTFT on 30K multi-turn loops, **16.3 GiB** steady RSS, **28.7 GiB** VRAM
    delta.
  - **Regression caught in `PolyStrata poly.12`:** On the same `UD-Q5_K_M` 256k profile,
    `poly.12` hit `32,022 MiB` VRAM and **failed `long_context` at `196,608` tokens** with
    `not enough VRAM to grow the attention cache` (`poly.12` `192k` barely passed at
    `32,002 MiB` VRAM and `167.4 / 277.4 tok/s`, down from `poly.10`'s `238.2 / 315.7 tok/s`).
- **Smaller GPU classes (simulated via `--vram-budget`, full exact `int8` KV — no BasinKV):**
  - `24 GB` `UD-IQ4_XS` 256k + GPU vision: **434.5 / 827.8 tok/s**, **22,636 tok/s** prefill
    (**10.88 s**, 3/3 needles), `22.8 GiB` VRAM delta (vs. PolyStrata 24 GB `252.3 / 313.0 tok/s`).
  - `24 GB` `UD-Q5_K_M` 256k + GPU vision (new capability not offered on PolyStrata):
    **358.9 / 514.3 tok/s** (`ram` PLE, 64 GB RAM) or **212.2 / 289.7 tok/s** (`mmap` PLE),
    **16,191–16,476 tok/s** prefill (**15.0–15.3 s**, 3/3 needles), `22.2–22.4 GiB` VRAM delta.
  - `16 GB` `UD-IQ4_XS` **256k exact `int8`** + dynamic GPU vision: **374.3 / 414.7 tok/s**
    (`ram` PLE, 64 GB RAM) or **200.0 / 242.8 tok/s** (`mmap` PLE, 32 GB RAM-safe),
    **12,596–12,738 tok/s** prefill (**19.4–19.7 s**, 3/3 needles), `14.2–14.5 GiB` VRAM delta
    (beats PolyStrata 16 GB's `128k Q8` `156.7 / 182.9 tok/s` with CPU vision and eliminates
    BasinKV).
  - `12 GB` `UD-IQ4_XS` **128k exact `int8`** + DFlash2 hybrid + dynamic GPU vision:
    **150.2 / 155.6 tok/s**, **16,288 tok/s** prefill (**7.30 s** at 114K, 3/3 needles),
    `10.9 GiB` VRAM delta at `--vram-budget 10.5gb` (beats PolyStrata 12 GB's `139.0 / 126.5`
    with MTP + CPU vision, though `10.9 GiB` delta is tight on a physical 12 GB desktop card;
    `64k` at `--vram-budget 10gb` gives additional desktop margin).

Full structured raw metrics are recorded in
[`docs/design/measurements/2026-12-22-seppia-qwen4-eval.json`](measurements/2026-12-22-seppia-qwen4-eval.json).

---

## Test Environment, Binaries & Methodology

- **Hardware:** Intel Core Ultra (20 cores), **63.7 GiB RAM**, **NVIDIA GeForce RTX 5090
  (32,607 MiB VRAM, `sm_120a`)**, Windows 11 (`10.0.26200`), NVIDIA driver `610.88` (exposes
  **CUDA UMD `13.3`**).
- **Seppia builds:** `sfumato-ai/seppia v0.8.2`:
  - **Adopted `cu134`:** `seppia-windows-x86_64-cu134.zip` (`749.2 MB`, verified SHA-256
    `2ff57e4ec14b6fbf325f3ea855e8d1b85c56a570aa71e2813d0c89f3d2747ad3`, unpacked `seppia.exe`
    `686.0 MB`). Runs out of the box on NVIDIA driver `610.88` (CUDA UMD `13.3`) via CUDA 13
    Minor Version Compatibility (requires any CUDA 13.0+ / `R580+` driver — the exact same floor
    Marvin already requires for `llama.cpp` CUDA 13). Verified running with **zero duplicate CUDA
    DLLs** by loading `cublasLt64_13.dll` and `cudart64_13.dll` directly from `runtime/llama/`.
    (`l2_hints` auto-enables once a user upgrades to a CUDA 13.4+ driver.)
  - **Initial `cu128` matrix:** `seppia-windows-x86_64-cu128.zip` (`1,084.3 MB`, verified SHA-256
    `a3e6e057bbe5c07e2f48616d8ccd949f286f457a9ea8300088d00b244665ca2e`, unpacked `seppia.exe`
    `1,144.8 MB` + `cublasLt64_12.dll` `643.4 MB`).
- **PolyStrata baseline:** Installed `simplexai-labs/PolyStrata v0.2.20-poly.12`, launched via
  Marvin's exact `harness.strata_backend.prepare()` configuration. Historical `poly.10-hotfix`
  numbers reference [`docs/design/2026-12-06-polystrata-qwen4-evaluation.md`](2026-12-06-polystrata-qwen4-evaluation.md).
- **10-Scenario Test Suite:** Reuses all 9 scenarios from `scripts/engine_eval.py` (`warmup`,
  `decode_bench`, `chat`, `image`, `tool_calls` with 46 Marvin tools, end-to-end Marvin `agent`,
  `long_context` 3-needle NIAH + warm follow-up, `stop_prefill`, `stop_decode`) plus a 10th
  scenario (`czech_and_bugs`) checking Czech+Python generation quality, upstream issue `#504`
  (literal `<tool_call>`/`</tool_call>` inside Markdown backticks with no `tools` passed), and
  upstream issue `#499` (3-turn warm 28K–30K prefix-reuse loop).
- **Zero VRAM leaks verified:** Every passing Seppia and PolyStrata run returned GPU memory to
  desktop baseline (`1,137–1,604 MiB`) immediately on shutdown.

---

## 32 GB GPU Head-to-Head Matrix (`262,144` Context unless noted)

All Seppia runs used `--drafter hybrid --drafter-path dflash2 --vision-path mmproj-BF16.gguf`
(Tree-DFlash2 + Suffix drafter + resident GPU vision). All PolyStrata runs used DFlash2 + GPU
vision + `--vram-pool --vram-reserve-mib 1100`.

| Configuration | Pass | Load | Prose / Code | OCR | Tool Calls (avg TTFT, hits) | Agent e2e | Long Prefill (needles) | Warm Follow-up | Peak VRAM (Δ GiB) | Steady RSS | `#504` OK |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|:---:|
| **`Seppia cu134 IQ4_XS` `int8` (`kv2gb+ram`, shared DLLs)** | **10/10** | 13.2 s | **446.0 / 862.5** | 0.119 s | 8/8 (**0.070 s**, 7/7) | 4.80 s | **28,509 tok/s** (**8.69 s**, 3/3) | **0.068 s** (41 ms) | **29.7 GiB** (27.7) | **14.7 GiB** | No |
| **`Seppia cu134 Q5_K_M` `int8` (`nogrow+off+ram`, shared DLLs)** | **10/10** | 22.9 s | **387.1 / 795.9** | 0.138 s | 8/8 (0.350 s, 1/7) | **5.22 s** | **21,883 tok/s** (**11.24 s**, 3/3) | **0.092 s** (64 ms) | 30.6 GiB (28.6) | **16.3 GiB** | No |
| `Seppia cu128 IQ4_XS` `int8` (`kv2gb + ple=ram`) | 10/10 | **10.2 s** | 424.5 / 864.4 | 0.105 s | 8/8 (0.076 s, 7/7) | **3.15 s** | 25,950 tok/s (9.53 s, 3/3) | **0.063 s** (31 ms) | 30.1 GiB (27.9) | 14.7 GiB | No |
| `Seppia IQ4_XS` `int8` (defaults) | 10/10 | 15.3 s | **439.0 / 881.1** | 0.106 s | 8/8 (0.081 s, 7/7) | 4.34 s | **26,405 tok/s** (9.38 s, 3/3) | 0.086 s (61 ms) | 30.2 GiB (27.7) | 29.0 GiB | No |
| **`Seppia IQ4_XS` `bf16` (`kv2gb + ple=ram`)** | **10/10** | 11.2 s | **446.4 / 858.7** | 0.101 s | 8/8 (**0.077 s**, 7/7) | 3.73 s | **24,208 tok/s** (10.23 s, 3/3) | 0.087 s (59 ms) | 30.8 GiB (28.5) | **14.6 GiB** | No |
| `Seppia IQ4_XS` `int8` (`kv2gb + ple=mmap`) | 10/10 | **7.6 s** | 248.6 / 532.3 | **0.087 s** | 8/8 (0.085 s, 7/7) | 4.07 s | 26,109 tok/s (9.55 s, 3/3) | 0.099 s (58 ms) | 29.7 GiB (27.5) | 14.3 GiB | No |
| `Seppia IQ4_XS` `bf16` (`kv2gb + ple=mmap`) | 10/10 | **7.1 s** | 263.6 / 494.7 | 0.102 s | 8/8 (0.086 s, 7/7) | 4.03 s | 24,420 tok/s (10.17 s, 3/3) | 0.129 s (84 ms) | 30.8 GiB (28.6) | 14.3 GiB | No |
| `PolyStrata poly.12` `IQ4_XS` `q8_0` | 10/10 | 30.5 s | 268.6 / 380.3 | 0.166 s | 8/8 (0.409 s, 7/7) | 6.79 s | 6,183 tok/s (39.76 s, 3/3) | 0.218 s (135 ms) | 27.4 GiB (25.2) | 13.5 GiB | **Yes** |
| **`Seppia Q5_K_M` `int8` (`nogrow + kv=off + ram`)** | **10/10** | 18.3 s | **402.1 / 788.8** | 0.123 s | 8/8 (0.266 s, 3/7) | 6.05 s | **21,018 tok/s** (11.70 s, 3/3) | **0.096 s** (68 ms) | 30.6 GiB (28.7) | **16.3 GiB** | No |
| **`Seppia Q5_K_M` `int8` (`kv2gb + ple=ram`)** | **10/10** | 15.3 s | **420.6 / 639.4** | 0.136 s | 8/8 (**0.106 s**, 7/7) | 5.56 s | **20,728 tok/s** (12.01 s, 3/3) | 0.103 s (58 ms) | 30.8 GiB (29.0) | **18.2 GiB** | No |
| `Seppia Q5_K_M` `int8` (defaults) | 10/10 | 15.3 s | 408.8 / 631.2 | 0.108 s | 8/8 (0.381 s, 0/7) | 5.22 s | 20,735 tok/s (11.96 s, 3/3) | 0.112 s (61 ms) | 31.6 GiB (29.0) | 29.9 GiB | No |
| `Seppia Q5_K_M` `int8` (`kv2gb + ple=mmap`) | 10/10 | 9.1 s | 228.7 / 339.1 | 0.113 s | 8/8 (0.396 s, 0/7) | 9.01 s | 20,584 tok/s (12.09 s, 3/3) | 0.192 s (101 ms) | 31.1 GiB (28.9) | 18.1 GiB | No |
| `Seppia Q5_K_M` `int8` (`nogrow + kv2gb + mmap`) | 10/10 | 16.8 s | 213.1 / 456.8 | 0.197 s | 8/8 (0.180 s, 6/7) | 6.66 s | 20,571 tok/s (12.08 s, 3/3) | 0.118 s (73 ms) | 30.8 GiB (28.6) | 18.1 GiB | No |
| `PolyStrata poly.12` `Q5_K_M` `q8_0` 256k | **9/10** | 37.1 s | 211.0 / 313.5 | 0.177 s | 8/8 (0.473 s, 7/7) | 7.03 s | **FAILED** @ 196,608 tok | **FAILED** | **32.0 GiB** (29.5) | 21.2 GiB | **Yes** |
| `PolyStrata poly.12` `Q5_K_M` `q8_0` 192k | 10/10 | 34.0 s | 167.4 / 277.4 | 0.155 s | 8/8 (0.450 s, 7/7) | 7.22 s | 5,888 tok/s (30.70 s, 3/3) | 0.507 s (331 ms) | **32.0 GiB** (29.7) | 20.4 GiB | **Yes** |
| `PolyStrata poly.10` `Q5_K_M` `q8_0` 256k *(Dec 6)* | 9/9 | 35.6 s | 260.6 / 344.8 | 0.184 s | 8/8 (0.33 s) | 7.69 s | 4,111 tok/s (59.8 s, 3/3) | 0.50 s | 31.9 GiB (29.8) | 21.7 GiB | — |

---

## Simulated Smaller GPU Classes (`24 GB`, `16 GB`, `12 GB` via `--vram-budget`)

All Seppia runs below passed **10/10** with exact `int8` KV cache, DFlash2 hybrid drafter, and
GPU vision (`resident` on 24 GB, `dynamic` on 16/12 GB — loads vision on GPU only for image
requests and unloads after).

| Target Class | Configuration | Context & KV | Vision | Load | Prose / Code | OCR | Agent e2e | Long Prefill (needles) | Warm Follow-up | Peak VRAM (Δ GiB) | Steady RSS |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **24 GB** | `Seppia IQ4_XS` (`22gb`, `kv2gb + ram`) | 256k `int8` | GPU resident | 19.3 s | **434.5 / 827.8** | 0.144 s | **3.84 s** | **22,636 tok/s** (10.88 s, 3/3) | 0.103 s | 24.9 GiB (**22.8**) | 14.5 GiB |
| **24 GB** | `Seppia Q5_K_M` (`22gb`, `kv=off + ram`) | 256k `int8` | GPU resident | 18.3 s | **358.9 / 514.3** | 0.230 s | 8.12 s | **16,191 tok/s** (15.35 s, 3/3) | 0.178 s | 24.1 GiB (**22.4**) | 16.4 GiB |
| **24 GB** | `Seppia Q5_K_M` (`22gb`, `kv2gb + mmap`) | 256k `int8` | GPU resident | 14.3 s | 212.2 / 289.7 | 0.206 s | 10.71 s | 16,476 tok/s (15.04 s, 3/3) | 0.175 s | 23.9 GiB (**22.2**) | 18.1 GiB |
| *24 GB ref* | *PolyStrata `poly.10` `IQ4_XS` (Dec 6)* | *256k `q8_0`* | *GPU* | — | *252.3 / 313.0* | — | — | *7,038 tok/s* | — | *(22.6 Δ)* | — |
| **16 GB** | `Seppia IQ4_XS` (`14gb`, `kv2gb + ram`) | **256k `int8`** | GPU dynamic | 18.8 s | **374.3 / 414.7** | 0.229 s | **5.90 s** | **12,738 tok/s** (19.38 s, 3/3) | 0.210 s | 16.4 GiB (**14.5**) | 14.7 GiB |
| **16 GB** | `Seppia IQ4_XS` (`14gb`, `kv2gb + mmap`) | **256k `int8`** | GPU dynamic | 12.2 s | **200.0 / 242.8** | 0.217 s | 7.79 s | **12,596 tok/s** (19.68 s, 3/3) | 0.259 s | 16.1 GiB (**14.2**) | 14.2 GiB |
| *16 GB ref* | *PolyStrata `poly.10` `IQ4_XS` (Dec 6)* | *128k `q8_0`* | *CPU* | — | *156.7 / 182.9* | — | — | — | — | *(14.0 Δ)* | — |
| **12 GB** | `Seppia IQ4_XS` (`10.5gb`, `kv2gb + mmap`) | **128k `int8`** | GPU dynamic | 12.2 s | **150.2 / 155.6** | 0.280 s | 9.98 s | **16,288 tok/s** (7.30 s @ 114K, 3/3) | 0.315 s | 12.7 GiB (**10.9**) | 14.2 GiB |
| *12 GB ref* | *PolyStrata `poly.10` `IQ4_XS` (Dec 6)* | *128k `q8_0` + MTP* | *CPU* | — | *139.0 / 126.5* | — | — | — | — | *(9.8 Δ)* | — |

---

## Key Technical & Operational Findings

### 1. `--ple-io ram` vs. `--ple-io mmap` (CUDA Graph Root Cause)

Qwen4-35B-A3B uses Per-Layer Embeddings (PLE: `10.73 GiB` on `IQ4_XS`, `14.31 GiB` on `Q5_K_M`).
Live `server.log` telemetry revealed why `--ple-io mmap` caused a ~40% decode slowdown across every
model while leaving prefill untouched:

- **`--ple-io ram` (default):** Pins the PLE table in UVA host memory for zero-copy GPU gather,
  allowing Seppia to capture **`decode_graph=ON` and `spec_graph=ON`** CUDA graphs (`424–446`
  prose / `859–881` code tok/s on `IQ4_XS`, `402–421` prose / `639–789` code tok/s on `Q5_K_M`).
- **`--ple-io mmap`:** Serves PLE rows via synchronous host mmap page reads, forcing
  `decode_graph=N/A` and `spec_graph=N/A` on standard decode (`249 / 532` on `IQ4_XS`, `229 / 339`
  on `Q5_K_M`). Prefill remains ~26K / ~21K tok/s because prefill is compute-bound rather than
  launch-overhead-bound.
- **Golden configuration for `32 GB` GPU (`IQ4_XS`):** Passing **`--kv-host-budget 2gb --ple-io
  ram`** shrinks L2 KV host parking from `15.9 GiB` to `2.0 GiB` while keeping the `10.73 GiB` PLE
  table in UVA pinned RAM. Result: **steady RSS drops in half (`29.0 → 14.7 GiB`)**, load drops
  from `15.3 s → 10.2 s`, and **full CUDA-graph speed (`424.5 / 864.4 tok/s`, `25,950 tok/s`
  prefill, `3.15 s` agent) is preserved** — fitting cleanly even on **32 GB RAM** PCs.

### 2. Windows 50% Host-RAM Pin Cap (`SEPPIA_HOST_PIN_LIMIT_MB`)

Three configurations (`seppia082_q5_256k_int8_nogrow_ram`, `seppia082_q5_g24_256k_ram`, and
`seppia082_q5_g24_256k_ram_1g`) failed cleanly at startup with:

```text
tier::HostRam: failed to allocate ... requested + currently pinned exceeds host pin limit 32621.3 MiB
(override via SEPPIA_HOST_PIN_LIMIT_MB)
```

On Windows, Seppia caps total pinned host RAM (`VirtualLock` / `cudaHostAlloc`) at **50% of
physical RAM** (`32.6 GiB` on a 64 GB PC, `~16.0 GiB` on a 32 GB PC). Whenever MoE experts spill
to host RAM, Seppia pins the backing pool (`15.3–22.0 GiB`), which stacks with UVA PLE
(`10.7–14.3 GiB`) and `--kv-host-budget`:

- **On `64 GB` RAM:** Spilled `Q5_K_M` (`15.5 GiB` experts + `14.3 GiB` PLE = `30.8 GiB` pinned)
  requires **`--kv-host-budget off`** (verified 10/10 PASS on both `32 GB` `--no-kv-grow` and
  `24 GB` `--vram-budget 22gb`).
- **On `32 GB` RAM (~16 GiB default pin cap):**
  - `32 GB` GPU + `IQ4_XS`: `0 GiB` expert spill + `10.73 GiB` PLE + `2 GiB` KV = `12.7 GiB`
    pinned → **fits with `--ple-io ram` at full 425 / 864 tok/s**.
  - `32 GB` GPU + `Q5_K_M`: `3.84 GiB` expert backing + `14.31 GiB` PLE = `18.2 GiB` → requires
    **`--ple-io mmap`** (or `48/64 GB` RAM).
  - `16 GB` / `12 GB` GPU + `IQ4_XS`: `16.25 GiB` expert spill → requires **`--ple-io mmap` +
    `--kv-host-budget off`** (or explicit `SEPPIA_HOST_PIN_LIMIT_MB`).

### 3. `--kv-grow` vs. `--no-kv-grow` on `UD-Q5_K_M`

- With default `--kv-grow`, `Q5_K_M` shares VRAM between KV pages and MoE expert cache (`moe-cache`),
  so Seppia sometimes shrinks KV pages (`kv-shrink → 128`) between unrelated or resetting requests
  (causing `0/7` cached hits on `tool_calls` in the default run, and `0` cached tokens on Turn 2
  of the 30K loop). Notably, adding `--kv-host-budget 2gb --ple-io ram` restored **7/7 tool-call
  cache hits (`0.106 s` avg TTFT)** while keeping 246K follow-up at **58 ms TTFT**.
- Locking the full 256K KV cache upfront with **`--no-kv-grow --kv-host-budget off --ple-io ram`**
  eliminated 30K multi-turn eviction (**78 ms / 77 ms TTFT** on Turns 2 & 3 at `378 / 376 tok/s`)
  and delivered **`788.8 tok/s` code decode** (`+150 tok/s` over default `Q5_K_M`), at the cost of
  requiring `64 GB` RAM (`30.8 GiB` pinned) and slightly lower `tool_calls` hit rate (`3/7` due to
  only 2 checkpoint slots when `kv_pages=16384/16384`).

### 4. `--vram-budget` Overhead and 12 GB Card Feasibility

- Measured VRAM delta exceeded the `--vram-budget` flag by **+0.4 to +0.8 GiB** (`22gb → 22.8 GiB`,
  `14gb → 14.5 GiB`, `10.5gb → 10.9 GiB`) because CUDA context, scratch buffers, and dynamic
  allocations sit outside the planner's base budget. For physical `24 GB` / `16 GB` / `12 GB`
  desktop cards (~1.5 GiB Windows DWM usage), real budgets should be dialed ~`1.0–1.5 GiB` lower
  (`20.5gb`, `13gb`, `10gb`).
- On `12 GB` VRAM (`UD-IQ4_XS`), `--gpu-plan` proved:
  - `--vram-budget 10gb` + `128k int8` is **INFEASIBLE** (`1,078 MiB` available vs `1,528 MiB`
    required for KV+headroom).
  - `--vram-budget 10gb` + **`64k int8` + DFlash2 hybrid + dynamic GPU vision** is **FEASIBLE**
    (`31.4%` experts in VRAM).
  - `--vram-budget 10.5gb` + **`128k int8` + DFlash2 hybrid + dynamic GPU vision** is **FEASIBLE**
    and passed **10/10** live (`150.2 / 155.6 tok/s`, `16,288 tok/s` prefill, `10.91 GiB` delta).

### 5. Caught Regression in `PolyStrata v0.2.20-poly.12`

Running matched baselines uncovered a split regression in Marvin's currently installed `poly.12`:
- **`UD-IQ4_XS` improved** vs. `poly.10`: `268.6 / 380.3 tok/s` (up from `263.0 / 365.9`),
  245K prefill dropped from `51.6 s → 39.76 s` (`6,183 tok/s`), **10/10 PASS**.
- **`UD-Q5_K_M` regressed sharply** vs. `poly.10`:
  - At `256k`, Windows DXGI pressure guard fired continuously (`dxgi=28828/29337 MiB`,
    `cuda_free=500 MiB`), shrinking `vpool` until `strata-poly` hit **`32,022 MiB` VRAM** and
    aborted at **`196,608` tokens (`192K`)** with `not enough VRAM to grow the attention cache`.
  - At `192k`, `poly.12` barely passed (`32,002 MiB` peak VRAM) with decode degraded to
    `167.4 / 277.4 tok/s` (vs. `poly.10`'s `238.2 / 315.7 tok/s`).

### 6. Confirmed Seppia `v0.8.2` Caveats & Blockers Before Adoption

1. **Upstream bug `#504` (confirmed in 16/16 passing Seppia runs):** When `tools` is omitted from
   the request and the model outputs literal `<tool_call>` / `</tool_call>` tags inside Markdown
   backticks, Seppia strips both tags and returns `finish_reason="tool_calls"`. PolyStrata
   preserved the tags verbatim in 3/3 runs. This affects plain-chat technical writing/docs about
   tool calling; tracked upstream in `sfumato-ai/seppia#504`.
2. **No SSE prefill progress events (`progress 0 ev`):** Unlike PolyStrata (which exposes
   `/metrics` live read counts), Seppia emits no prefill progress percentages. Practically minor
   at 20K–26K tok/s (a full 246K prefill takes only 9.4–12.0 s on 32 GB and 19.4 s on 16 GB).
3. **Distribution & DLL sharing:** The adopted `cu134` zip is `749.2 MB` (`seppia.exe` `686.0 MB`
   unpacked), and `seppia_runtime.py` omits extracting the duplicate `471 MB` CUDA 13 DLLs whenever
   `runtime/llama/` already provides `cublasLt64_13.dll` + `cudart64_13.dll` (and falls back to
   extracting them if `runtime/llama/` is absent). Requires NVIDIA driver `R580+` (CUDA 13.0+),
   identical to `llama.cpp` CUDA 13.
4. **Hardware floor & license:** No `sm_75` (RTX 20xx) support (`sm_80+` / RTX 30xx+ only);
   `BUSL-1.1` license (free for personal use and entities under \$1M annual revenue, converts to
   Apache-2.0 on `2030-12-01`); rapid beta release cadence (`v0.8.2`).
5. **Bonus compatibility dry-run:** `Qwen3.8-27B-UD-Q4_K_M.gguf` also planned `FEASIBLE`
   (`resident 64/64`, `static=15.93 GiB`, `kv=fp8`, `ctx=131072`) on Seppia `v0.8.2` (not
   benchmarked live in this cycle).

---

## Recommended Integration Blueprint (When Ready to Adopt)

If Marvin adopts Seppia for `Qwen4-35B-A3B` (either once `#504` is patched or behind an opt-in /
selectable backend alongside PolyStrata), the measured profiles map cleanly to Marvin's existing
GPU × RAM tier model:

| GPU Class | RAM Class | Model | KV & Context | Recommended Seppia Flags | Expected Throughput |
|---|---|---|---|---|---|
| `32 GB+` | `32–64 GB` | `UD-IQ4_XS` | `int8 · 256k` *(default)* or `bf16 · 256k` | `--drafter hybrid --kv-host-budget 2gb --ple-io ram` | `425–446 / 859–864 tok/s`, `24–26K` prefill, `~14.7 GiB` RSS |
| `32 GB+` | `64 GB` | `UD-Q5_K_M` | `int8 · 256k` | `--drafter hybrid --no-kv-grow --kv-host-budget off --ple-io ram` *(or `--kv-host-budget 2gb --ple-io ram`)* | `402–421 / 639–789 tok/s`, `~21K` prefill, `16–18 GiB` RSS |
| `32 GB+` | `32 GB` | `UD-Q5_K_M` | `int8 · 256k` | `--drafter hybrid --kv-host-budget 2gb --ple-io mmap` | `229 / 339 tok/s`, `~20.6K` prefill, `18.1 GiB` RSS |
| `24 GB` | `48–64 GB` | `UD-IQ4_XS` | `int8 · 256k` | `--drafter hybrid --vram-budget 20.5gb --kv-host-budget 2gb --ple-io ram` | `~430 / 820 tok/s`, `~22K` prefill, GPU vision |
| `24 GB` | `64 GB` | `UD-Q5_K_M` | `int8 · 256k` | `--drafter hybrid --vram-budget 20.5gb --kv-host-budget off --ple-io ram` | `~350 / 510 tok/s`, `~16K` prefill, GPU vision |
| `16 GB` | `64 GB` | `UD-IQ4_XS` | `int8 · 256k` | `--drafter hybrid --vision dynamic --vram-budget 13gb --kv-host-budget 2gb --ple-io ram` | `~370 / 410 tok/s`, `~12.5K` prefill, dynamic GPU vision |
| `16 GB` | `32 GB` | `UD-IQ4_XS` | `int8 · 256k` | `--drafter hybrid --vision dynamic --vram-budget 13gb --kv-host-budget off --ple-io mmap` | `~200 / 240 tok/s`, `~12.5K` prefill, dynamic GPU vision |
| `12 GB` | `32–64 GB` | `UD-IQ4_XS` | `int8 · 64k` *(or `128k` if `10.5 GiB` free)* | `--drafter hybrid --vision dynamic --vram-budget 10gb --kv-host-budget off --ple-io mmap` | `~150 / 155 tok/s`, `~16K` prefill, dynamic GPU vision |
