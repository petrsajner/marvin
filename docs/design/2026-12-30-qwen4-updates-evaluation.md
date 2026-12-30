# Qwen4-35B-A3B Updates Evaluation (`Seppia v0.8.7 cu134`, `Unsloth UD3.5`, `DSpine2`) — 2026-12-30

## Executive Summary & Recommendations

Full isolated evaluation completed on **NVIDIA GeForce RTX 5090 (32 GB VRAM, 63.7 GiB RAM, Windows 11,
driver `610.88`, CUDA UMD `13.3`)** comparing every recent Qwen4-35B-A3B update against Marvin's
baseline in [`docs/design/2026-12-22-seppia-qwen4-evaluation.md`](2026-12-22-seppia-qwen4-evaluation.md).
Zero changes were made to Marvin's production runtime, model folders, or configuration; all staged
binaries and weights lived under `C:\Users\Petr\AppData\Local\EngineEval\qwen4-2026-12-30\`.
Every run returned VRAM cleanly to desktop baseline (`2,003–2,267 MiB`).

| Area Evaluated | Verdict | One-Line Reason |
|---|---|---|
| **`Seppia v0.8.7` (`cu134`) vs. `v0.8.2` (`cu134`)** | **WAIT / CONDITIONAL** | Fixes `#504` (`6/6` pass), beats `v0.8.2` on **16 GB** (`+27%` code, `+31%` prefill) and on **Tree-DFlash2** (`pp=0.0`, `thinking=True`: `443.3 / 747.9` vs. `421.5 / 727.0 tok/s`), **but regresses on `32 GB` `IQ4_XS` 248K prefill (`24.2–24.5K` vs. `28.2–28.5K tok/s`, `-14%`) and on `non_thinking` (`pp=1.5`) fallback (`325–380 / 734–780` vs. `446–465 / 863–884 tok/s`).** Wait for upstream `v0.8.8`/`#703` fix (or adopt only if `#504` + 16 GB speed outweigh the `IQ4_XS` prefill/`pp=1.5` delta). |
| **Unsloth Dynamic v3.5 (`UD-IQ4_XS` & `UD-Q5_K_M`)** | **SKIP (no-op)** | Forensic SHA-256 + Hugging Face revision diff proved **neither `UD-IQ4_XS` nor `UD-Q5_K_M` was updated by the Dec 28 UD3.5 release.** All layers `blk.0..39`, embeddings, `output.weight`, and shard 2 (Engram/PLE) are **bit-for-bit identical** to Marvin's pinned `85a51187` (Dec 4). Only the unused embedded `blk.40` (MTP/`nextn`) layer changed on Dec 7. |
| **`DSpine2` (`tencent/Qwen4-35B-A3B-DSpine2-b8`)** | **SKIP** | **Not supported by Seppia (`v0.8.7` or `main`).** Tested live on **Infernix `windows-2026.12.29.1`** (`NVIDIA-NVFP4-Dense8`, 256k `int8`): **DFlash2 decisively beat DSpine2** on short decode (`541.8 / 1,076.4` vs. `532.8 / 1,020.4 tok/s`), 30K warm Turn 2 (`795.9` vs. `735.3 tok/s`), and **245K long decode (`509.6 / 943.4` vs. `432.0 / 811.5 tok/s`, `+18% / +16%`)**. |
| **Bonus Discovery: `Infernix 2026.12.29.1` + `Qwen4 NVFP4-Dense8` + `DFlash2`** | **STRONG 64 GB RAM CANDIDATE** | Fastest Qwen4 runtime measured on RTX 5090: **`541.8 / 1,076.4 tok/s`**, **`30,083 tok/s` prefill (`8.20 s` @ 245K)**, **`509.6 / 943.4 tok/s` at 245K context**, `tool_calls` 8/8 (`0.091 s` avg TTFT, `7/7` hits), `#504=True`, `quality_bench` `7/8` in `10.31 s` (`20,547` r_chars). Trade-off: requires **`~39.2 GiB` steady RSS** (peak `44.3 GiB`, Blackwell + 64 GB RAM only — unlike Seppia's `13.1–14.7 GiB` RSS). |

Full structured measurements are recorded in
[`docs/design/measurements/2026-12-30-qwen4-updates-eval.json`](measurements/2026-12-30-qwen4-updates-eval.json).

---

## 1. Seppia `v0.8.7` (`cu134`) vs. `v0.8.2` (`cu134`)

Tested with Marvin's exact shared-DLL layout (`cublasLt64_13.dll` and `cudart64_13.dll` loaded from
`runtime/llama/`). `seppia v0.8.7` (`seppia-windows-x86_64-cu134.zip`, `849,015,490` B, SHA-256
`eccddaa714632a0b637f43a12fc13938e43205bdacd2f8a558610c7dd67ab23b`) runs out of the box on NVIDIA
driver `610.88` (CUDA UMD `13.3`).

### Key Behavioral Changes (`--gpu-plan` & `server.log`)
- **`l2_hints=ON(cache_hint)`** is now enabled even on driver `610.88` (CUDA UMD `13.3`); `v0.8.2`
  reported `l2_hints=OFF(runtime 13.3, needs 13.4+)`.
- **`embed_host=on`** is enabled by default (`static` VRAM dropped `3.61 → 3.23 GiB` on `IQ4_XS`
  and `3.85 → 3.01 GiB` on `Q5_K_M`).
- **DFlash2 tree budget doubled** to `Tree-DFlash2 (int8 | T<=16 user) + Suffix` (up from
  `T<=8`, and `Q5_K_M` switched from `int4` to `int8`).
- **Scratch allocation grew substantially:** `739.9 MiB → 5,523.8 MiB` (`IQ4_XS` `int8`),
  `3,094.6 MiB` (`IQ4_XS` `bf16`), `2,816.5 MiB` (`Q5_K_M` `kv2gb`), reducing `rec_max_slots`
  (`64 → 21` on `IQ4_XS`, `32 → 2` on `Q5_K_M`).
- **`vision=dynamic`** is now auto-selected on `Q5_K_M 32 GB` and `IQ4_XS 24 GB` (vs. `resident`
  in `v0.8.2`).
- **Upstream issue `#504` is FIXED:** In **6/6** passing `v0.8.7` runs (plus both Infernix runs),
  literal `` `<tool_call>` `` and `` `</tool_call>` `` inside Markdown backticks with no `tools`
  supplied were preserved verbatim (`finish_reason != "tool_calls"`). `v0.8.2` still failed in our
  back-to-back rerun (`diag_082_iq4_rerun`).
- **Upstream issue `#704` (MoE slot underfill) does NOT reproduce on RTX 5090:** `g24` filled
  `256/256` slots (`40/40` layers) and `g16` filled `148/256` slots (`57.8%`).

### Head-to-Head Matrix (`262,144` Context, Existing `85a51187` Weights)

| Configuration | Pass | Load | Prose / Code (`pp=1.5`) | OCR | Tool Calls (avg TTFT, hits) | Agent e2e | Long Prefill (needles) | Warm Follow-up | Peak VRAM (Δ GiB) | Steady RSS | `#504` OK |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|:---:|
| `v0.8.2` `IQ4_XS` `int8` *(Dec 22)* | 10/10 | 13.2 s | 446.0 / 862.5 | 0.119 s | 8/8 (**0.074 s**, 7/7) | 4.80 s | **28,509 tok/s** (8.69 s, 3/3) | **0.068 s** | 29.7 GiB (27.7) | 14.4 GiB | No |
| `v0.8.2` `IQ4_XS` `int8` *(Dec 30 rerun)* | 4/4 | **11.7 s** | **465.1 / 884.3** | — | — | — | **28,175 tok/s** (3/3) | — | 29.7 GiB (27.7) | 14.3 GiB | No |
| `v0.8.7` `IQ4_XS` `int8` *(default)* | 10/10 | 26.6 s* | 325.5 / 734.4 | 0.235 s | 8/8 (0.182 s, 7/7) | 7.20 s | 22,735 tok/s (3/3) | — | 27.8 GiB (**25.5**) | **12.8 GiB** | **Yes** |
| `v0.8.7` `IQ4_XS` `int8` *(quiet rerun)* | 2/2 | 22.4 s | — | — | — | — | 24,205 tok/s (3/3) | — | — (**25.8**) | — | — |
| `v0.8.7` `IQ4_XS` `int8` *(`ckpt=0`, `#703`)* | 3/3 | 16.3 s | 364.5 / 752.0 | — | — | — | 24,479 tok/s (3/3) | — | — (25.8) | **12.7 GiB** | — |
| `v0.8.7` `IQ4_XS` `bf16` | 10/10 | 17.4 s | 330.1 / 736.1 | 0.128 s | 8/8 (0.201 s, 7/7) | 5.77 s | 22,598 tok/s (3/3) | — | — (**26.8**) | **12.7 GiB** | **Yes** |
| `v0.8.2` `Q5_K_M` `nogrow` *(Dec 22)* | 10/10 | 22.9 s | **387.1 / 795.9** | 0.138 s | 8/8 (0.353 s, 1/7) | **5.22 s** | **21,883 tok/s** (11.24 s, 3/3) | **0.092 s** | 30.6 GiB (28.6) | 15.9 GiB | No |
| `v0.8.7` `Q5_K_M` `nogrow` | 10/10 | 31.1 s* | 317.5 / 704.2 | 0.191 s | 8/8 (0.395 s, 1/7) | 6.27 s | 20,392 tok/s (12.10 s, 3/3) | 0.153 s | 29.3 GiB (**27.1**) | 16.5 GiB | **Yes** |
| `v0.8.2` `Q5_K_M` `kv2gb` *(Dec 22)* | 10/10 | 15.3 s | **420.6** / 639.4 | 0.136 s | 8/8 (**0.106 s**, 7/7) | 5.56 s | 20,728 tok/s (12.01 s, 3/3) | 0.103 s | 30.8 GiB (29.0) | 17.8 GiB | No |
| `v0.8.7` `Q5_K_M` `kv2gb` | 10/10 | 32.6 s* | 357.0 / **757.1** | 0.226 s | 8/8 (0.164 s, 7/7) | **4.64 s** | 20,437 tok/s (3/3) | — | — (**28.1**) | **17.3 GiB** | **Yes** |
| `v0.8.2` `IQ4_XS` `g24` *(Dec 22)* | 10/10 | 19.3 s | **434.5 / 827.8** | 0.144 s | — | **3.84 s** | **22,636 tok/s** (10.88 s, 3/3) | **0.103 s** | 24.9 GiB (22.8) | 14.2 GiB | No |
| `v0.8.7` `IQ4_XS` `g24` *(`256/256` slots)* | 10/10 | 30.1 s* | 374.8 / 725.5 | **0.075 s** | 8/8 (0.139 s, 7/7) | 5.24 s | 22,527 tok/s (10.90 s, 3/3) | 0.404 s | — (**22.3**) | **13.4 GiB** | **Yes** |
| `v0.8.2` `IQ4_XS` `g16` *(Dec 22)* | 10/10 | 18.8 s | **374.3** / 414.7 | 0.229 s | — | **5.90 s** | 12,738 tok/s (19.38 s, 3/3) | **0.210 s** | 16.4 GiB (14.5) | 14.3 GiB | No |
| `v0.8.7` `IQ4_XS` `g16` *(`148/256` slots)* | 10/10 | 24.5 s* | 318.1 / **527.7** | 0.195 s | 8/8 (0.182 s, 7/7) | 7.03 s | **16,687 tok/s** (14.76 s, 3/3) | 0.428 s | — (14.4) | **12.9 GiB** | **Yes** |

*\*Initial Phase A runs overlapped with background weight downloads, which inflated `load_s`; the quiet-system rerun confirmed `load_s=22.4 s` and `long_prefill=24,205 tok/s`.*

### Root Cause of the `decode_bench` Prose/Code Gap (`presence_penalty` vs. `Tree-DFlash2`)

Server logs revealed **`[seppia:perf:warn] tree_verify_disabled(x1: active logit modifiers)`** on
every `thinking=False` request because Marvin's `non_thinking` sampling sets
`presence_penalty: 1.5`. A controlled back-to-back A/B on `IQ4_XS` (`256k int8`) isolated both
regimes:

| Regime (`IQ4_XS` `256k int8`, RTX 5090) | `v0.8.2` Server / Wall | `v0.8.7` Server / Wall | Delta (Server) |
|---|---:|---:|---:|
| **`pp=0.0`, `temp=0.7` (`Tree-DFlash2` ON)** — Prose | 421.5 / 382.3 tok/s | **443.3 / 425.5 tok/s** | **`+5.2%`** |
| **`pp=0.0`, `temp=0.7` (`Tree-DFlash2` ON)** — Code | 727.0 / 721.7 tok/s | **747.9 / 740.0 tok/s** | **`+2.9%`** |
| **`pp=0.0`, greedy** — Prose / Code *(UD3.5 vs. OLD)* | — | **524.5–526.4 / 886.6–892.6 tok/s** | — |
| **`pp=1.5`, `temp=0.7` (`tree_verify_disabled`)** — Prose | **457.6 / 444.7 tok/s** | 379.9 / 364.7 tok/s | **`-17.0%`** |
| **`pp=1.5`, `temp=0.7` (`tree_verify_disabled`)** — Code | **874.8 / 867.7 tok/s** | 780.1 / 769.7 tok/s | **`-10.8%`** |

Additionally, `SEPPIA_CHECKPOINT_SLOTS=0` (upstream issue `#703`) recovered `+12.0%` prose
(`325.5 → 364.5`) and `+7.7%` prefill (`22,735 → 24,479 tok/s`) on `v0.8.7` default `IQ4_XS`.
In `thinking=True` (`pp=0.0`, `quality_bench`), `v0.8.7` `IQ4_XS` decoded at **738–993 tok/s**.

---

## 2. Unsloth Dynamic v3.5 Forensic Audit (`UD-IQ4_XS` & `UD-Q5_K_M`)

Comparing Hugging Face revisions of `unsloth/Qwen4-35B-A3B-GGUF` — Marvin's pinned **`85a51187`**
(Dec 4), post-MTP **`3260a77d6f`** (Dec 9), and current `main` **`e1bd2361e1`** (Dec 29, post
UD3.5) — revealed a critical fact before trusting surface benchmark noise:

- **Dec 28 Unsloth Dynamic v3.5 did NOT touch `UD-IQ4_XS` or `UD-Q5_K_M`!**
  - **Actually updated on Dec 28 (11 quants):** `UD-IQ1_S`, `UD-IQ1_M`, `UD-IQ2_XXS`, `UD-IQ2_XS`,
    `UD-Q2_K_XL`, `UD-IQ3_XXS`, `UD-IQ3_S`, `UD-Q3_K_XL`, **`UD-Q4_K_XL`** (`24.72 → 25.10 GB`),
    `UD-Q6_K`, and `UD-Q8_K_XL` (`40.53 → 41.65 GB`).
  - **Unchanged on Dec 28 (11 quants):** `UD-IQ2_S`, `UD-IQ2_M`, **`UD-IQ4_XS`**, `UD-IQ4_NL`,
    `UD-Q4_K_S`, `UD-Q4_K_M`, `UD-Q5_K_S`, **`UD-Q5_K_M`**, `UD-Q5_K_XL`, `UD-Q6_K_XL`, `Q8_0`.
- **Full-file byte-by-byte diff (`85a51187` vs. `e1bd2361e1`) on shard 1:**
  - `UD-IQ4_XS` (`20,516,282,464` B): differs **only** at `0x475c30460..0x499290060`
    (`593.89 MB`) — **exclusively `blk.40` (optional MTP/`nextn` layer)** from the Dec 7
    `Official Qwen4 MTP update`.
  - `UD-Q5_K_M` (`27,017,822,816` B): differs **only** at `0x5eb290460..0x615574260`
    (`707.67 MB`) — **exclusively `blk.40` (optional MTP/`nextn` layer)**.
  - Shard 2 (Engram/PLE) and `mmproj-BF16.gguf` are **byte-for-byte identical** (`419b93856e79...`,
    `936673997e47...`, `db3ccef72749...`).
- **Confirmed empirically:**
  - Because Seppia uses external `RadixArk/Qwen4-35B-A3B-Dflash2` (ignoring `blk.40`), `UD-Q5_K_M`
    `85a51187` and `e1bd2361e1` produced **byte-identical `quality_bench` scores, reasoning counts,
    and completion tokens (`5/8`, `34,376` reasoning chars, `9,700` completion tokens across all 8
    tasks)**.
  - Greedy `pp=0.0` `UD-IQ4_XS` was likewise identical (`526.4 / 886.6` vs. `524.5 / 892.6 tok/s`
    server-side). Updating Marvin's pinned SHA-256s for `UD-IQ4_XS` / `UD-Q5_K_M` would force a
    47.5 GB re-download with zero user benefit. *(If UD3.5 is ever wanted, `UD-Q4_K_XL` is the
    quant that actually received the Dec 28 calibration.)*

---

## 3. DSpine2 & `Infernix windows-2026.12.29.1` (`Qwen4-35B-A3B-NVIDIA-NVFP4-Dense8`)

### Ecosystem Support Check
- **Seppia `v0.8.7` (and `main`):** **NO DSpine2 support.** `--drafter` accepts only
  `{auto,none,dspark,dflash2,mtp,suffix,hybrid}`.
- **Infernix `windows-2026.12.29.1`:** **Native DSpine2 support** via
  `--spec dspine --draft-model Qwen4-35B-A3B-DSpine2-NVFP4-Infernix.infernix` (`388.9 MB`,
  SHA-256 `c76be1eb...`), tested alongside `Qwen4-35B-A3B-NVIDIA-NVFP4-Dense8-Infernix.infernix`
  (`24.02 GB`) and the required separate FP8 PLE volume `Qwen4-35B-A3B-NVFP4-Infernix.ngram`
  (`20.48 GB`). Both passed `--plan` easily at `256k` `int8` (`416,832` KV tokens for DFlash2,
  `382,976` KV tokens for DSpine2).

### Head-to-Head Results (`262,144` Context, `int8` KV, `--vision`, RTX 5090)

| Metric | **Infernix DFlash2** | **Infernix DSpine2** | Seppia `v0.8.2` `IQ4_XS` | Seppia `v0.8.7` `IQ4_XS` |
|---|---:|---:|---:|---:|
| Pass | **10/10** | **10/10** | 10/10 | 10/10 |
| Load time | 14.7 s | **13.4 s** | 11.7–13.2 s | 19.4–22.4 s |
| Short Prose / Code (`pp=1.5`) | **541.8 / 1,076.4 tok/s** | 532.8 / 1,020.4 tok/s | 446–465 / 863–884 | 325–381 / 734–786 *(526 / 887 greedy)* |
| Vision OCR | 0.099 s | **0.091 s** | 0.119 s | 0.213–0.235 s |
| Tool Calls (8/8, avg TTFT, hits) | 0.091 s (**7/7**) | **0.087 s** (**7/7**) | **0.074 s** (7/7) | 0.182 s (7/7) |
| Agent e2e *(req count)* | 5.61 s *(9r, 7,111 r_ch)* | **2.82 s** *(9r, 787 r_ch)* | 4.80 s *(7r)* | 4.79–7.20 s *(7r)* |
| Long Prefill (244–248K) | **30,083 tok/s** (**8.20 s**) | 29,961 tok/s (8.21 s) | 28,175–28,509 | 24,205–24,529 |
| Warm 245K Follow-up (TTFT) | **0.052 s** (**31 ms**) | 0.071 s (44 ms) | 0.068 s (41 ms) | — |
| **Long Decode @ 245K (Prose / Code)** | **509.6 / 943.4 tok/s** | 432.0 / 811.5 tok/s | — | 310–365 / 578–634 |
| **30K Warm Multi-Turn (Turn 2 decode)** | **795.9 tok/s** (**44 ms** TTFT) | 735.3 tok/s (48 ms TTFT) | 484.2 tok/s | — |
| Czech + Python decode | 533.2 tok/s | **564.8 tok/s** | 535.7 tok/s | — |
| Issue `#504` preserved | **Yes** | **Yes** | No | **Yes** |
| Peak VRAM Δ | 28.29 GiB | 28.30 GiB | 27.74 GiB | **25.48–25.92 GiB** |
| **Steady Host RSS (peak)** | 39.2 GiB *(44.3)* | 39.9 GiB *(43.0)* | **14.4 GiB** | **12.8–13.0 GiB** |

**Why DSpine2 lost to DFlash2 here:** Despite the model card's claim of `+9%` on long contexts,
on Infernix `2026.12.29.1` with `--draft-tokens auto` (and omitting `--lm-head-draft` per the
DSpine2 README), **DFlash2 was `+18.0%` faster prose (`509.6` vs. `432.0`) and `+16.3%` faster code
(`943.4` vs. `811.5`) at 245K context**, and `+1.7% / +5.5%` faster on short prompts. DSpine2 only
led on Czech (`564.8` vs. `533.2`), load (`13.4` vs. `14.7 s`), and OCR (`0.091` vs. `0.099 s`).
*(Note: the `agent` wall difference `2.82 s` vs. `5.61 s` was driven by thinking length `787` vs.
`7,111` chars from sampling variance rather than drafter speed.)*

---

## 4. Deterministic 8-Task `quality_bench` Summary (`temp=0`, `thinking=high`)

| Model / Engine | Pass | Total Reasoning Chars | Total Completion Tokens | Wall Time | Notes |
|---|---:|---:|---:|---:|---|
| `UD-IQ4_XS` (`85a51187`, Seppia `v0.8.7`) | **7/8** | 24,374 | 11,096 | 14.63 s | Failed `graph_k_skips` (AssertionError) |
| `UD-IQ4_XS` (`e1bd2361`, Seppia `v0.8.7`) | **7/8** | 21,630 | 10,581 | 13.89 s | Same weights in `blk.0..39`; variance only on `expr_eval` |
| `UD-Q5_K_M` (`85a51187`, Seppia `v0.8.7`) | 5/8 | 34,376 | 9,700* | 21.06 s | `graph_k_skips` aborted by `ReasoningLoopGuard` (`r=12,013`)* |
| `UD-Q5_K_M` (`e1bd2361`, Seppia `v0.8.7`) | 5/8 | 34,376 | 9,700* | 21.06 s | **Bit-for-bit identical** to `85a51187` across all 8 tasks |
| `NVIDIA-NVFP4-Dense8` (Infernix `DFlash2`) | **7/8** | **20,547** | **9,920** | **10.31 s** | Fastest e2e (`-30%` vs. `IQ4_XS`, `-51%` vs. `Q5_K_M`) |

*\*When Marvin's `ReasoningLoopGuard` cancels a stream for circling (`doubt_min_chars=12,000`),
final SSE `usage` is omitted so `completion_tokens` logs as `0` for that task.*

---

## Practical Next Steps (No Production Changes Made)

1. **Keep pinned `85a51187` for `UD-IQ4_XS` and `UD-Q5_K_M`** — do not waste 47.5 GB re-downloading
   identical `blk.0..39` weights. If UD3.5 is worth testing separately later, evaluate **`UD-Q4_K_XL`
   (UD3.5)**, which actually received the Dec 28 calibration.
2. **Hold off on bumping `seppia_runtime.py` from `v0.8.2` to `v0.8.7`** until upstream resolves
   the `#703` checkpoint overhead and the `14%` `IQ4_XS` prefill / `pp=1.5` fallback gap (note that
   `v0.8.7` *does* already fix `#504` and boosts `16 GB` GPUs by `+27%` code / `+31%` prefill).
3. **Do not adopt `DSpine2`** — neither Seppia supports it nor did it beat DFlash2 on Infernix.
4. **Optional future track (Blackwell + 64 GB RAM only):** `Infernix 2026.12.29.1` +
   `Qwen4-35B-A3B-NVIDIA-NVFP4-Dense8` + `DFlash2` (`44.5 GB` download, `39.2 GiB` steady RSS) is the
   new absolute speed king on RTX 5090 (`542 / 1,076 tok/s`, `30.1K tok/s` prefill, **`510 / 943 tok/s`
   at 245K context**).
