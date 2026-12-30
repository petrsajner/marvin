# Model watch list

This list records models the owner reviewed but did not adopt. Each entry says what would make it worth a new
look. Scores are the Artificial Analysis Intelligence Index from public sources at the time of review, not
measurements in Marvin. For comparison, Marvin 1.19.0 ships:

- Qwen 3.8 Flash-Next on Strata, index 40, about 110 tok/s on an RTX 5090 with 64 GB RAM;
- Qwen 3.8 27B, index 34;
- Nemotron 3.5 Lightning, index 24.

## Watching

### Looped Qwen3.8-Flash-Next recurrent-depth adapter (reviewed 3 December 2026)

The owner marked this as a promising quality upgrade for Marvin's top model, to be revisited once upstream engines ship it as a polished, prebuilt option rather than a source-only fork.

- **Adapter (zero base-weight edits):** 268 MB FP32 drop-in overlay (70.2M parameters, 0.056% of base, MIT license) that runs core layers `16..31` twice (`T = 2`, 48 -> 64 effective layers; optionally `T = 3`) with isolated per-pass GDN/QSA states while sharing 100% of the frozen base weights and RAM experts:
  - [`alesha-pro/Looped-Qwen3.8-Flash-Next`](https://huggingface.co/alesha-pro/Looped-Qwen3.8-Flash-Next) (`ckpt_final.safetensors`, Stage 2 RLVR): full 64k paired eval (731 items, FP8 H200) reports **+8.00 pp** on LiveCodeBench v6 (`77.71% -> 85.71%`) with **-34.2% fewer thinking tokens** and **-2.1% wall-clock**, keeping `DFlash2` compatible (88.5–91.1% acceptance). Regresses non-thinking Direct coding (`-4.27 pp` on HumanEval+ Direct).
  - [`sliderforthewin/Looped-Qwen3.8-Flash-Next`](https://huggingface.co/sliderforthewin/Looped-Qwen3.8-Flash-Next) (2 December 2026 merged 268 MB adapter by Jason Titus & `@superalesha`): combines the RLVR `<think>` scaffold with readout-protected Direct tuning, recovering Direct coding (`93.90%` HumanEval+ Direct) and improving 24k `<think>` scores further (`AIME 2025` `86.67%`, `GPQA` `92.00%`, `-35.8%` tokens).
- **Expected impact on Marvin's hardware (RTX 5090 32 GB + 64 GB RAM):**
  - **Speed:** ~30% slower per token (64 vs 48 layers; roughly ~105–145 tok/s decode and ~4,700 tok/s prefill on Strata), offset on deep reasoning tasks by ~34% fewer thinking tokens. Direct/short turns lose speed unless per-request `T = 1` bypass (`--loop-direct-t1`) is active.
  - **Memory:** +0 GB expert RAM; +268 MiB adapter VRAM (+70–90 MiB lazy `T = 1` CUDA graph bank) plus **+33% QSA KV cache VRAM** (`12 -> 16` QSA layers at `T = 2`), which will require new measured placements in `harness/measured_profiles.py` (especially on 12–16 GB cards).
- **Engine status and why it was not adopted yet:**
  - [`alesha-pro/Strata`](https://github.com/alesha-pro/Strata/tree/feat/looped-qwen4exp) (`feat/looped-qwen4exp`) is a Linux-oriented source-only fork (~308 commits behind `Niko1221/Strata` v0.2.24) with no prebuilt Windows binaries.
  - Mainline `Niko1221/Strata` **PR #7673** (draft, opened 2 December 2026) ports `--loop-adapter` cleanly onto `main` and adds `--loop-direct-t1`, per-request `loop_passes`, and `<think>`-gated `LoopCD-Hidden`.
  - `Wallawalla47/Infernix` (Marvin's fastest Blackwell backend, 197–282 tok/s with exact 16-bit activations and 6.9 GiB free RAM) has open **PR #96** (2–3 December 2026) for Looped Qwen3.8-27B (`--loop-adapter`), with Flash-Next not yet supported.
  - Published accuracy gains were measured on FP8 only — quality on `IQ3_S` GSQ-RCO, Marvin's 68-tool Development agent, vision, and Czech prose has not been verified yet.
- **Note on the companion refusal vector (`alesha-pro/Qwen3.8-Flash-Next-abliterated-GSQ-RCO-Strata-GGUF`):** Its GGUF shards are byte-for-byte identical to Marvin's pinned `ISTA-DASLab` revision `ed59f920...`; only the 480 KB runtime refusal vector is new. Both Strata (`0.2.17+` `--control-vector-scaled --cvec-mode project`) and Infernix (`2026.11.27+` `--ablate`) already support runtime refusal projection, so it can be evaluated independently only if an opt-in uncensored toggle is ever wanted.
- **Look again when any of these happens:**
  - `Niko1221/Strata` merges PR #7673 (or equivalent) and ships official prebuilt Windows CUDA 13 binaries with `--loop-adapter` and `--loop-direct-t1` / per-request `loop_passes`;
  - `Wallawalla47/Infernix` ships `--loop-adapter` support for `Qwen3.8-Flash-Next` in an official Windows release;
  - the upstream adapter settles on a stable recommended checkpoint (`sliderforthewin` merged vs `alesha-pro`).
- **First step:** Run an isolated Phase 0 A/B evaluation (`scripts/engine_eval.py` plus coding, 68-tool agent, vision, and Czech prose comparisons) on existing `IQ3_S` weights (`T = 1` vs `T = 2` with `--loop-direct-t1`), and record measured VRAM placements for `harness/measured_profiles.py` before integrating an opt-in toggle or mode-aware depth control into Marvin.

### GLM-5.3-Flash on Project Maya (reviewed 20 October 2026)

The owner marked this as an interesting variant whose development should be followed.

- **Model:** Z.ai GLM-5.3-Flash, 321B total, about 18B active per token, MIT license, text and images.
  Index 42, two points above Flash-Next.
- **Engine:** [Project Maya](https://github.com/mw00/project-maya), MIT, v1.1.16 (`abc09c7`, 19 October 2026).
  - It is built on Strata, and its server keeps Strata's command line
    (`serve/server.py --engine strata --config`). `/health` reports `"service": "maya"`.
  - It adds `return_progress` prefill progress.
  - Marvin's Strata backend is therefore the likely integration path.
  - Maya also runs DeepSeek-V4.1-Flash-1017 on a separate engine, `maya-ds4`.
- **Weights:** Maya's own GGUF quants (Hugging Face `peasantsmith/GLM-5.3-Flash-Maya-GGUF`):
  - Maya-S: 96.5 GB, 97.9% of the FP8 model's zero-shot accuracy;
  - Maya-M: 116 GB;
  - Maya-L: 156.3 GB, 99.2%.
- **Closest reported machine:** a user report in Maya's README (#139, v1.1.3): RTX 5090 32 GB, i9-13900K,
  64 GB RAM, Windows 11, Maya-S at 128k. It wrote answers at **23 tok/s** and read prompts at **2,173 tok/s**.
  Against Flash-Next on the owner's PC that is about 5x slower to answer and 2-3x slower to read.
- **Why it was not adopted yet:**
  - Windows is experimental, with no prebuilt binaries. It needs a source build with VS 2022 and the CUDA toolkit.
  - The engine pins all free RAM except about 6 GB.
  - Two index points do not yet justify the speed loss.
- **Look again when any of these happens:**
  - Maya publishes Windows release binaries, or its Windows support leaves experimental status;
  - a measured RTX 5090 + 64 GB result reaches roughly 40 tok/s or more;
  - a newer GLM Flash, or a Maya quant, widens the quality gap over Flash-Next;
  - mainline llama.cpp runs it (PR #27754 status was unclear).
- **First step:** an evaluation script in the style of `scripts/strata_eval.py`, run on the owner's PC with
  Marvin's client, tools and images, before any change to Marvin.

## Reviewed, not adopted

| Model | Reviewed | Decision | Revisit when |
|---|---|---|---|
| Liquid LFM2.5-24B-A2B (24B, 2.45B active, text only) | 15 Oct 2026 | Wait | An independent index score above 34 |
| NVIDIA Nemotron 3.5 Super VL (120B-A12B, index 26), Bolt 74B-A9B (21.4) | 17 Oct 2026 | Keep Nemotron 3.5 Lightning | A Nemotron above the Qwen models |
| DeepSeek-V4.1-Flash-1017 (748B, 16B active, index 45) | 18 Oct / 27 Nov 2026 | Wait | Even with ISTA-DASLab IQ2_XXS (~100 GB) + Engram (~103 GB), 64 GB RAM forces heavy NVMe streaming (~10–25 tok/s). Revisit on 128–256 GB RAM or for a smaller successor. |
| PrismML Ternary Bonsai 2.5 27B (`Q2_0`, 7.67 GB + 0.93 GB vision, Apache 2.0) | 27 Nov 2026 | **Adopted as `bonsai25`** | Added alongside `q2` (`UD-Q2_K_XL`): 2× context on 12 GB (64k Q8 / 128k Q4), full 256k Q4 on 16 GB, +16–17% faster decode, better agentic coding & OCR; `q2` stays beside it for cleaner free-form Czech prose. Revisit `PTQ1_0` (5.93 GB) when merged into upstream `llama.cpp`. |
| Qwen4-35B-A3B (`UD-IQ4_XS` 32.9 GB & `UD-Q5_K_M` 43.3 GB, Unsloth GGUF, Apache 2.0) | 4–6 Dec 2026 | **Adopted as `qwen4_iq4` & `qwen4_q5` on PolyStrata** | Initially qualified on `llama.cpp b12974` (4 Dec), then migrated to **PolyStrata `v0.2.20-poly.10-hotfix`** + `RadixArk/Qwen4-35B-A3B-Dflash2` (6 Dec) reusing the same GGUFs and `runtime/llama` CUDA 13 DLLs. Full 9/9 `engine_eval` pass across 4 configs: `UD-Q5_K_M` 256k Q8 + DFlash2 at **261/345 tok/s** (4,111 pp, 3/3 needles, 7.7 s agent, 21.7 GiB RSS); `UD-IQ4_XS` 256k Q8 + DFlash2 at **263/366 tok/s** (23.7 GiB VRAM, 13.6 GiB RSS), scaling down to 12–24 GB GPUs (128k Q8 + opt-in 256k BasinKV). Added `auto` per-mode thinking, `reasoning_loop_recovery: "recover"`, and effort-aware `ReasoningLoopGuard` to eliminate Qwen4 overthinking without breaking KV prefix cache. |
| Mistral Large 4 (~1T, index ~38, weights due late October), Small 4 119B-A6B (index ~20) | 20 Oct 2026 | Not adopted | A Mistral that beats Flash-Next and fits the PC |
| **Mistral 5 Nano (NemoChonk-Nano-95B-A7B-Preview, 95B/7B MoE, AA v5.0.2 index 35.7, native MXFP4 experts + BF16 dense + vision + MTP)** | 24 Dec 2026 *(upgraded 30 Dec 2026)* | **Adopted as `mistral5_infernix` (retired Flash-Next)** | Qualified on `Infernix windows-2026.12.21` (24 Dec) and upgraded to **`windows-2026.12.29.1`** (30 Dec, [eval](2026-12-30-infernix-2026-12-29-evaluation.md)): `10/10` across `32 GB dense8` (+15.4% prose, +8.8% 245K prefill to 6,354 tok/s, -19% load, -0.84 GiB RSS), `32 GB exact` (12.0 s load, 4,262 pp), `24 GB dense8` (6,341 pp, 39.6 GiB RSS vs 44.8 GiB), and `qwen27b_infernix` (`10/10`, +56.4% JSON, +44.5% 30K Turn 2, fixed OCR). Replaced `Qwen3.8-Flash-Next` (`flash_next_*`). Revisit non-Blackwell 24 GB (`UD-Q8_K_XL` GGUF) once Seppia fixes `ckpt=0` spilled prefix caching and 245K prefill VRAM overshoot (`v0.8.4+`). |
| Xiaomi MiMo-V2.6-Flash (309B, 15B active, index 38) | 20 Oct 2026 | Not adopted | A version above Flash-Next |
