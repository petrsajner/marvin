# Mistral 5 Nano (NemoChonk-Nano-95B-A7B-Preview) — Phase 0 Evaluation and Infernix Integration

**Date:** 2026-12-24
**Reference machine:** Windows 11, Intel Core Ultra 7 265K (20 cores), 63.7 GiB RAM, NVIDIA GeForce RTX 5090 (32,607 MiB VRAM, Blackwell `sm_120`, driver `610.88`, CUDA UMD 13.3), NVMe SSD
**Raw measurements:** [2026-12-24-mistral5-nano-eval.json](measurements/2026-12-24-mistral5-nano-eval.json)

## 1. Decision Summary

- **Adopted:** `mistral5_infernix` (`wallawalla47/Mistral-5-Nano-95B-A7B-Infernix`, 58.6 GiB two-part lossless artifact containing native MXFP4 experts, FP8/BF16 dense weights, built-in Pixtral vision, and built-in MTP speculative head) running on **`Infernix windows-2026.12.21`** for **24 GB and 32 GB+ Blackwell (RTX 50-series) GPUs with 64 GB+ RAM**.
- **Retired:** `Qwen3.8-Flash-Next` (`flash_next_strata`, `flash_next_strata_iq2`, `flash_next_infernix`) removed from the built-in model menu and `strata-offline` removed from the Full installer payload, with clean `REPLACED_MODELS` migrations (`flash_next_infernix` -> `mistral5_infernix`, `flash_next_strata` -> `qwen4_q5`, `flash_next_strata_iq2` -> `qwen4_iq4`, `flash_next_q3` -> `qwen4_q5`).
- **Deferred (non-Blackwell 24 GB GGUF):** `Seppia v0.8.3` (`UD-Q8_K_XL` GGUF) and `llama.cpp b13678` were evaluated on the same PC and deferred until upstream Seppia fixes spilled prefix caching (`ckpt=0`) and 245K prefill VRAM overshoot (`v0.8.4+`).

## 2. Why Mistral 5 Nano Replaces Qwen3.8-Flash-Next

- **Quality jump (Artificial Analysis v5.0.2):** Intelligence Index **35.7** vs Qwen3.8-Flash-Next **28.2** (+7.5) and Qwen4-35B-A3B **24.7** (+11.0); AutomationBench **70.2**, Terminal-Bench 4.1 **32.8**, AA-Omniscience non-hallucination **82.4%** (vs 53.2% on Flash-Next).
- **Smaller, lossless footprint:** 58.6 GiB total in two files (vs 85.9 GiB + 776 MB drafter for `flash_next_infernix`, or 84.5 GiB + ~7 GiB packs/MTP for `flash_next_strata`), with **native MXFP4 experts** (zero re-quantization loss) and **FP8 (`dense8`) or 100% BF16 (`exact`) dense weights** from the exact same files.
- **Zero-compromise 256k speed and memory headroom:** Faster than Flash-Next on both 32 GB and 24 GB while leaving **14.7 GiB free RAM** on 32 GB and **9.5 GiB free RAM** on 24 GB (64 GB machine).

## 3. Isolated Phase 0 Engine Comparison (All Tested Live on This PC)

All runs tested at 256k context (`int8` KV where supported) against the full 12-item Marvin harness suite (prose, code, 245K needle prefill + warm follow-up, 8-step 46-tool chain, real Marvin `Agent` e2e, vision OCR + dense Czech invoice OCR, prefill/decode STOP, Czech prose/reasoning, `#504` literal `<tool_call>` regression, refusal/tool restraint).

| Engine / Profile | Target GPU | Load | Prose / Code tok/s | 245K Prefill | Warm Follow-up | 8-Tool Chain | Peak VRAM (Delta) | Steady RSS (Free RAM) | Score |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Infernix `2026.12.21` `dense8` (default)** | **32 GB** | **17.0 s** | **265.3 / 256.3** (69% MTP) | **6,125 tok/s** (40.1 s) | **0.145 s** (99.98% hit) | **6.8 s** (7/7 hits) | **30.20 GiB (29.49)** | **38.35 GiB (14.7 GiB)** | **11/12** |
| **Infernix `2026.12.21` `exact` (BF16 dense)** | **32 GB** | **16.6 s** | **204.9 / 193.4** | **4,004 tok/s** (61.2 s) | **0.471 s** (99.98% hit) | **8.7 s** (7/7 hits) | **30.25 GiB (29.53)** | **39.77 GiB (13.4 GiB)** | **11/12** |
| **Infernix `2026.12.21` `dense8` (24 GB cap)** | **24 GB** | **17.6 s** | **165.6 / 184.3** | **5,916 tok/s** (41.5 s) | **0.184 s** (99.98% hit) | **8.3 s** (7/7 hits) | **22.27 GiB (21.55)** | **44.84 GiB (9.5 GiB)** | **11/12** |
| Seppia `v0.8.3` `UD-Q8_K_XL` (MTP) | 32 GB | 15.8 s | 107.0 / 124.2 | 1,718 tok/s (143 s) | 127.6 s (`ckpt=0` bug) | 60.4 s (0/7 hits) | 30.89 GiB (30.18) | 37.82 GiB (14.0 GiB) | 8/12 |
| Seppia `v0.8.3` `UD-Q8_K_XL` (`20.5gb` budget) | 24 GB | 16.4 s | 89.2 / 104.5 | 1,750 tok/s (140 s) | 132.5 s (`ckpt=0` bug) | 71.1 s (0/7 hits) | **31.22 GiB (OOM on 24 GB)** | 41.32 GiB (11.1 GiB) | 7/12 |
| `llama.cpp b13678` `UD-Q8_K_XL` (`--n-cpu-moe 30`) | 24 GB | 25.0 s | 33.4 / 37.2 | 237 tok/s (8K = 34.5 s) | 0.99 s (cached) | 28.5 s (7/7 hits) | 21.79 GiB (21.08) | 54.15 GiB (0.3 GiB) | 10/12 |

### Notes on Single Non-Pass Item & Upstream Issues

1. **Dense Czech invoice OCR (`VS: 20260849`):** Across all three engines (Infernix, Seppia, `llama.cpp`), Mistral 5 Nano read 4/5 invoice fields accurately (including full Czech diacritics) and dropped one digit on the 8-digit variable symbol (`2260849`/`2026849`). The rendered canvas was verified unclipped, confirming an intrinsic Pixtral ViT quirk on dense digit runs rather than an engine defect.
2. **Seppia `v0.8.3` blockers (why non-Blackwell 24 GB is deferred):**
   - Spilled NemoChonk prefix caching failed (`ckpt=0` because `free < floor`), causing 0/7 cache hits in tool loops and ~130 s re-prefill on warm 245K follow-ups.
   - `--no-kv-grow` clipped effective context to 16 tokens.
   - `--vram-budget 20.5gb` transiently allocated **31.22 GiB VRAM** during 245K prefill, which would OOM a physical 24 GB card.
   - `DFlash2` drafter (`TensorFold`) gave lower speed than native `MTP` on 24 GB and `Q8_K_XL` needed ~60 s cold `file_mmap` warm-up.
3. **Driver note (Infernix `#120`):** Release `windows-2026.12.21` documented a potential `cudaErrorIllegalAddress` on drivers older than `621.47`. Zero CUDA faults occurred across all live runs (including 245K prefill, vision, STOP aborts, and multi-step tool loops) on driver `610.88`.

## 4. Required Harness Adaptations Implemented

1. **Infernix `2026.12.21` CLI change:** `--tolerant-tool-calls` now requires an explicit value (`--tolerant-tool-calls on`); updated in `harness/infernix_backend.py` for both `qwen27b_infernix` and `mistral5_infernix`.
2. **Weight precision, reasoning-loop handling, and explicit VRAM caps:** `harness/infernix_backend.py` passes `--weights` (`dense8` or `exact`), `--reasoning-loop conclude`, `--expert-ram-layout exclusive`, `--host-context-mib 2048`, `--spec auto`, `--vision`, and `--vram-headroom-mib` when `hardware.vram_gb` explicitly caps VRAM below detected GPU capacity (leaving DXGI auto-sizing untouched when `vram_gb == "auto"`).
3. **Always-reasoning model support:** Infernix rejects `chat_template_kwargs: {"enable_thinking": False}` and `reasoning_effort: "none"` with HTTP 400 on Mistral 5. `harness/llm.py` and `harness/servermgmt.py` (`touch_check_model`) now honor `always_thinking: True` and `reasoning_effort_param: "top_level"`, mapping `off` and summarization calls (`thinking=False`) to `reasoning_effort: "low"`, mapping UI `xhigh` -> `max` and `medium` -> `high`, supporting `[THINK]...[/THINK]` fallback, and applying per-model `reasoning_loop_limits` so verbose `low`-effort coding thoughts are not prematurely aborted.
4. **Mistral 5 sampling & embedded vision:** `Config.sampling()` omits `None` keys so Mistral 5 does not inherit Qwen's `top_k: 20`; `Config.has_vision()` fixes embedded-vision checks in `application.py`, `document_edit.py`, and `web_api.py`.
5. **Approved profiles (`harness/measured_profiles.py`):**
   - `32 GB`: `int8_256k_g32` (`dense8`, 29.49 GiB), `int8_128k_g32` (`dense8`), `exact_int8_256k_g32` (`exact` BF16 dense, 29.53 GiB), `exact_int8_128k_g32` (`exact`).
   - `24 GB`: `int8_256k_g24` (`dense8`, 21.55 GiB), `int8_128k_g24` (`dense8`).
   - `48 GB` / `96 GB`: derived from the 32 GB profiles (`DERIVED_MEASUREMENT_ID`).
   - All profiles require `min_ram_gb=64`, and `gpu.lower_memory_profiles()` preserves `weights` (`dense8` stays `dense8`, `exact` stays `exact`) during context-lowering recovery.
