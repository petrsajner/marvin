# PolyStrata (`strata-poly`) Evaluation for Qwen4-35B-A3B — 2026-12-06

## Summary & Decision

**Adopted (`2026-12-06`):** `qwen4_iq4` (`UD-IQ4_XS`) and `qwen4_q5` (`UD-Q5_K_M`) now run on
**PolyStrata** (`simplexai-labs/PolyStrata v0.2.20-poly.10-hotfix`, `strata-poly.exe` `0.1.66`)
paired with the official `RadixArk/Qwen4-35B-A3B-Dflash2` drafter (`790 MB`).

Compared against `llama.cpp b12974` on the exact same Unsloth Dynamic 2.0 GGUF weights
(`runtime/models/Qwen4-35B-A3B/`):

- **`UD-Q5_K_M` 256k Q8 + DFlash2 (`32 GB`):** **260.6 tok/s prose / 344.8 tok/s code**
  (vs. 128–163 tok/s on `llama.cpp`, **2.0–2.2× faster**), 4,111 tok/s long prefill (59.8 s at
  245,709 tokens, **3/3 needles**, **0.50 s** cached follow-up), **7.69 s** end-to-end coding agent
  (vs. 14.2 s), **0.184 s** vision OCR, **16.7–21.7 GiB** host RSS (lower than `llama.cpp`'s
  26.3 GiB).
- **`UD-IQ4_XS` 256k Q8 + DFlash2 (`32 GB`):** **263.0 tok/s prose / 365.9 tok/s code**
  (vs. 162–191 tok/s on `llama.cpp`), **4,766 tok/s** long prefill (51.6 s at 245,796 tokens,
  **3/3 needles**, **0.24 s** cached follow-up), **6.51 s** coding agent, **23.7 GiB** VRAM,
  **13.6 GiB** RSS. Optional `F16 · 256k` hits **282.7 / 342.9 tok/s** and **7,378 tok/s** prefill.
- **12–24 GB cards (`UD-IQ4_XS`):**
  - `24 GB`: **256k Q8 + DFlash2 + GPU vision** at **252.3 / 313.0 tok/s** (22.58 GiB VRAM,
    7,038 tok/s prefill).
  - `16 GB` (`32 GB+ RAM`, CPU vision): **128k Q8 + DFlash2** at **156.7 / 182.9 tok/s**
    (13.96 GiB VRAM), plus opt-in **BasinKV · 256k** at **132.1 / 136.9 tok/s** (13.72 GiB VRAM).
  - `12 GB` (`32 GB+ RAM`, CPU vision): **128k Q8 + embedded MTP** at **139.0 / 126.5 tok/s**
    (9.84 GiB VRAM), plus opt-in **BasinKV · 256k + DFlash2** at **113.5 / 101.9 tok/s**
    (9.70 GiB VRAM).

Full raw metrics are recorded in
[`docs/design/measurements/2026-12-06-polystrata-qwen4-phase0.json`](measurements/2026-12-06-polystrata-qwen4-phase0.json).

---

## Full 9-Scenario `scripts/engine_eval.py` Results (RTX 5090 32 GB, 64 GB RAM)

All 4 configurations passed **9/9 scenarios** (`warmup`, `decode_bench`, `chat`, `image`,
`tool_calls`, `agent`, `long_context`, `stop_prefill`, `stop_decode`, exit code `0`):

| Profile | Context & KV | Load | Prose / Code | OCR | Tool Calls | Agent e2e | Long Prefill | Cached Follow-up | Peak VRAM / RSS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `poly_q5_256k_q8_df2` | 256k Q8 + DFlash2 | 35.6 s | **260.6 / 344.8 tok/s** | 0.184 s | 8/8 (0.33 s) | **7.69 s** | 4,111 tok/s (59.8 s, 3/3) | **0.50 s** | 30.5–31.9 GiB / 21.7 GiB |
| `poly_q5_192k_q8_df2` | 192k Q8 + DFlash2 | 34.7 s | **238.2 / 315.7 tok/s** | 0.179 s | 8/8 (0.31 s) | **5.51 s** | 4,412 tok/s (40.9 s, 3/3) | **0.51 s** | 30.3–31.4 GiB / 21.0 GiB |
| `poly_q5_256k_basinkv_df2` | 256k BasinKV + DFlash2 | **18.3 s** | 190.2 / 220.3 tok/s | 0.171 s | 8/8 | 8.50 s | 2,298 tok/s (106.9 s, 3/3) | 0.95 s | 30.6 GiB flat / 19.7 GiB |
| `poly_iq4_256k_q8_df2` | 256k Q8 + DFlash2 | 30.5 s | **263.0 / 365.9 tok/s** | 0.162 s | 8/8 (0.30 s) | **6.51 s** | **4,766 tok/s** (51.6 s, 3/3) | **0.24 s** | 23.7 GiB Δ / 13.6 GiB |

---

## Key Operational Findings

1. **`--vram-pool --vram-reserve-mib 1100` is mandatory on Windows:** Without `--vram-pool`,
   Windows' DXGI pressure guard thrashed `strata-poly`'s expert arena at 256k on Q5, dropping
   throughput to ~100 tok/s. With `--vram-pool`, VRAM stays flat and decode runs at 260–366 tok/s.
2. **Zero RAM leak over 10 consecutive turns:** Host memory stabilized at `16,806 MiB RSS` /
   `35,401 MiB Private` from turn 3 through turn 10 (`+0 MiB` growth).
3. **Zero weight or CUDA duplication:** PolyStrata reads the existing `Qwen4-35B-A3B` GGUFs and
   `mmproj-BF16.gguf` in `runtime/models/Qwen4-35B-A3B/` (`models_root: "paths.models_dir"`),
   reuses CUDA 13 DLLs from `runtime/llama/` via `lib_dirs`, and reuses
   `requirements-strata-py312.lock` wheels from `runtime/strata-offline/wheels/`. Classic
   `Niko1221/Strata v0.2.17` in `runtime/strata/` remains untouched for `flash_next_strata*`.
4. **Qwen4 anti-overthinking (3 coordinated layers, preserving KV prefix cache):**
   - **Auto thinking mode (`"auto"`):** Resolves per work mode on Qwen4 (`low` in Discussion and
     Writing, `high` in Research, Development, and Computer) while resolving to `xhigh` on
     existing models (Qwen 3.8, Bonsai 2.5, Flash-Next). Explicit user selections always override.
   - **Server-side loop recovery & explicit sampling:** Generated PolyStrata configs set
     `"reasoning_loop_recovery": "recover"` and Marvin always passes explicit thinking sampling
     (`temperature=1.0, top_p=0.95, top_k=20`), keeping `preserve_thinking=true` intact so cached
     multi-turn prompts stay at 0.24–0.50 s.
   - **Effort-aware `ReasoningLoopGuard`:** Keeps the 4× verbatim loop detector for all levels
     (including unconstrained explicit `xhigh`), and adds non-verbatim self-doubt circling and
     generous soft ceilings for `low` (9k chars / 10 self-doubt markers after 4.5k chars) and
     `medium`/`high` (26k chars / 18 self-doubt markers after 12k chars).
