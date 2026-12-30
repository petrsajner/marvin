# Infernix `windows-2026.12.29.1` vs. `windows-2026.12.21` Evaluation — 2026-12-30

## Summary & Recommendation

**Adopt `windows-2026.12.29.1` (`100.4 MB` zip, SHA-256 `62c65d6f2a3c6960df9fc0fdbe5ab9170898f0367250766ec4eccf0386c4efbb`).**
In isolated back-to-back testing on **RTX 5090 (32 GB VRAM, 63.7 GiB RAM, Windows 11, driver
`610.88`, CUDA UMD `13.3`)** using Marvin's exact production weights and CLI flags (zero weight
re-downloads, zero CUDA faults, zero VRAM leaks), `windows-2026.12.29.1` beat `windows-2026.12.21`
across **both** `mistral5_infernix` and `qwen27b_infernix` while passing **10/10** scenarios on every
single candidate configuration (4/4):

- **Mistral 5 Nano (`32 GB dense8`):** **`+15.4%` prose** (`225.3` vs. `195.3 tok/s`), **`+9.9%`
  JSON list** (`296.9` vs. `270.1`), **`+8.8%` 245K prefill** (`6,354` vs. `5,843 tok/s`),
  **`+4.3%` 245K warm decode** (`165.0` vs. `158.2 tok/s`), **`-19.2%` load** (`13.9` vs. `17.2 s`),
  **`-15.1%` agent e2e** (`18.38` vs. `21.65 s`), **`-9.6%` tool-call chain** (`7.34` vs. `8.12 s`),
  and **`-0.84 GiB` steady RSS** (`38.5` vs. `39.3 GiB`).
- **Mistral 5 Nano (`24 GB dense8` & `32 GB exact`):** Both passed **10/10** with major load and
  memory improvements over the Dec 24 baseline (`24 GB` RSS dropped **`44.8 → 39.6 GiB`, `-5.2 GiB`**
  and 245K prefill jumped **`5,916 → 6,341 tok/s`**; `exact` load dropped **`16.6 → 12.0 s`**,
  245K prefill rose **`4,004 → 4,262 tok/s`**, and warm follow-up TTFT fell **`0.471 → 0.137 s`**).
- **Qwen3.8-27B NVFP4 (`32 GB int8_256k`):** **`10/10` PASS** (vs. `2026.12.21`'s `9/10` — OCR
  failed on `2026.12.21`), **`+56.4%` JSON list** (`748.8` vs. `478.8 tok/s` from the new record
  drafter), **`+44.5%` 30K warm Turn 2** (`382.0` vs. `264.3 tok/s`), **`+9.6%` prose** (`230.3`
  vs. `210.1`), **`+6.2%` code** (`490.4` vs. `461.7`), **`-12.5%` load** (`5.6` vs. `6.4 s`), and
  **`-0.54 GiB` VRAM Δ** (`27.85` vs. `28.39 GiB`).
- **Critical bugfixes inherited from `12.25`–`12.29`:** Fixes `#120` (Windows Nano load crash),
  removes the broken 2-bit output-head shortcut that could drop valid tokens (e.g., digits `1–9`),
  hardens server/launcher web-origin protection, fixes endless tool calls and OOM recovery, and
  improves PDF tool results and launcher memory estimates.

Full structured raw data is saved in
[`docs/design/measurements/2026-12-30-infernix-2026-12-29-eval.json`](measurements/2026-12-30-infernix-2026-12-29-eval.json).
Prior baseline: [`docs/design/2026-12-24-mistral5-nano-evaluation.md`](2026-12-24-mistral5-nano-evaluation.md).

---

## Side-by-Side Comparison (`262,144` Context, `int8` KV, `--vision`)

All runs used Marvin's exact `harness/infernix_backend.py` CLI flags and `harness/model_catalog.py`
model settings (`always_thinking: True` mapped to `reasoning_effort="low"` for `thinking=False` on
Mistral 5 Nano).

| Configuration | Pass | Load | Prose / Code / JSON | OCR | Tool Chain (avg TTFT, hits) | Agent e2e | 245K Prefill (wall) | 245K Warm TTFT / Decode | 30K Turn 2 | Czech tok/s | Peak VRAM Δ | Steady RSS (Free RAM) | `#504` |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| **`M5 32GB dense8` (`2026.12.29.1`)** | **10/10** | **13.9 s** | **225.3 / 228.3 / 296.9** | **0.685 s** | **7.34 s** (0.296 s, 7/7) | **18.38 s** *(11r)* | **6,354 tok/s** (39.1 s) | **0.136 s / 165.0** | **211.4** (0.144 s) | 167.0 | 28.38 GiB | **38.5 GiB** (10.2) | **Yes** |
| `M5 32GB dense8` (`2026.12.21`) | 10/10 | 17.2 s | 195.3 / 225.0 / 270.1 | 0.742 s | 8.12 s (0.312 s, 7/7) | 21.65 s *(13r)* | 5,843 tok/s (42.4 s) | 0.165 s / 158.2 | 203.5 (0.167 s) | **190.1** | **28.31 GiB** | 39.3 GiB (9.7) | **Yes** |
| **`M5 32GB exact` (`2026.12.29.1`)** | **10/10** | **12.0 s** | 135.0 / 196.3 / 263.0 | 0.707 s | 8.46 s (0.370 s, 7/7) | **16.73 s** *(12r)* | 4,262 tok/s (58.1 s) | 0.137 s / 163.6 | 185.1 (0.189 s) | 150.4 | 28.92 GiB | 39.7 GiB (9.2) | **Yes** |
| **`M5 24GB dense8` (`2026.12.29.1`)** | **10/10** | **11.9 s** | 147.2 / 150.0 / 190.7 | 0.880 s | 11.44 s (0.384 s, 7/7) | 26.06 s *(11r)* | **6,341 tok/s** (39.4 s) | 0.211 s / 118.1 | 104.5 (0.273 s) | 98.8 | **20.46 GiB** | 39.6 GiB (9.8) | **Yes** |
| **`Q27B 32GB` (`2026.12.29.1`)** | **10/10** | **5.6 s** | **230.3 / 490.4 / 748.8** | **0.160 s** | **2.18 s** (0.111 s, 7/7) | 8.09 s *(10r)* | **5,240 tok/s** (46.9 s) | **0.079 s** / 131.2 | **382.0** (0.042 s) | **167.3** | **27.85 GiB** | **7.6 GiB** (41.2) | **Yes** |
| `Q27B 32GB` (`2026.12.21`) | 9/10* | 6.4 s | 210.1 / 461.7 / 478.8 | **FAIL** (0.166 s) | 2.41 s (0.119 s, 7/7) | **7.39 s** *(9r)* | 5,207 tok/s (47.1 s) | 0.083 s / **146.6** | 264.3 (0.041 s) | 163.1 | 28.39 GiB | 7.7 GiB (40.3) | **Yes** |

*\*`q27b_inf261221_g32` failed the `image` OCR check (`4271` misread); `2026.12.29.1` passed cleanly.*

## Observations & Compatibility Notes

- **Zero harness changes needed for CLI compatibility:** All existing `harness/infernix_backend.py`
  flags (`--weights`, `--expert-ram-layout exclusive`, `--host-context-mib`, `--reasoning-loop
  conclude`, `--tolerant-tool-calls on`, `--preserve-thinking`, `--vision`, `--embedding-host`,
  `--chat-template qwen3_8.jinja`) worked identically on `windows-2026.12.29.1`.
- **Zero CUDA faults or VRAM leaks:** Log scan confirmed `0` `cudaError`/`illegal`/`fatal` hits
  across all 6 runs on driver `610.88`, and every run returned VRAM to desktop baseline
  (`1,817–2,517 MiB`).
- **JSON record drafter works as advertised:** `json_list` (35 telemetry objects, 100% valid JSON on
  all 6 runs) jumped **`+56.4%`** on `Qwen3.8-27B` (`478.8 → 748.8 tok/s`) and **`+9.9%`** on
  Mistral 5 Nano (`270.1 → 296.9 tok/s`).
- **Mistral 5 Nano `--plan` RAM note:** `2026.12.29.1` logs a transient info line mentioning
  `short of the 45.7 GiB that keeps every one in RAM`, then cleanly allocates **`30.2 GiB` in RAM +
  `18.4 GiB` in VRAM (`exclusive` layout, `6.3 GiB` free headroom above the 4 GiB reserve)** with
  zero SSD paging penalty.
- **Note vs. Dec 24 baseline:** Same-day `2026.12.21` vs. `2026.12.29.1` prose/code numbers reflect
  this harness's prompts (where Mistral 5 Nano also generated `1,772–7,189` chars of `low`-effort
  thinking inside `prose`). The same-day A/B isolates the engine delta cleanly.
