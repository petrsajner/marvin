# Live Vividia Pro Evaluation: Qwen4-35B-A3B vs Mistral 5 Nano

Date: 2026-12-31  
Hardware: NVIDIA GeForce RTX 5090 (32 GB VRAM)  
Software: Marvin `1.30.0`, Vividia Pro `0.17.75` (Streamable HTTP bridge `http://127.0.0.1:43721/mcp`, 55 live tools)  
Mode: `discussion` (`thinking=True`, `reasoning_effort=auto` -> resolved to `low` for both models)  
Raw measurements: [2026-12-31-vividia-qwen4-vs-mistral5-eval.json](measurements/2026-12-31-vividia-qwen4-vs-mistral5-eval.json)

## 1. Test Setup

Both models were run sequentially against the live Vividia Pro window through Marvin's real `Agent`, `LLMClient`, `build_registry`, `SafetyPolicy`, and `servermgmt` (using the installed `C:\Users\Petr\AppData\Local\QwenHarness` runtimes and isolated temporary sessions/workspaces):

- **Qwen4-35B-A3B (`qwen4_q5`)** — Seppia `v0.8.2` (`cu134`, `q8_0_256k`)
- **Mistral 5 Nano (`mistral5_infernix`)** — Infernix `windows-2026.12.29.1` (`int8_256k_g32`, `dense8`)

Vividia Pro auto-started cleanly via Marvin's `ensure_bridge()` in **3.83 s** and occupied ~70 MiB VRAM while idle (`2,013 -> 2,083 MiB`). Both models ran cleanly alongside it with ~700 MiB VRAM headroom and returned VRAM to baseline on shutdown.

### Standardized Tasks

1. **`discovery` (free read-only):** Read `vividia_guide`, `vividia_status`, `project_list`, `models_list(section="image")`, `tool_schema(generate)`, and `model_guide` for a fast inexpensive connected image model.
2. **`paint_and_relight_vision` (free local + VLM vision):** Inspect Paint/Relight schemas, build a `1280x720` dusk gradient canvas with a golden sun and bold editable `"MARVIN x VIVIDIA"` text, inspect it via `paint_state(look=true)`, and create a free local `two_tone` 3D lighting sphere with visual inspection.
3. **`paid_generate_qa_upscale` (2 small paid calls per model + VLM QA + curation + lineage):** Select a connected image model <= `$0.06/img`, run `generate(dryRun=true)`, generate **1** brass mechanical owl image (`16:9`, `1K`), inspect via `media_look`, rename and curate (`favorite=true`, `colorTag="blue"`, honest QA note), run **1** `image_upscale(mode="crisp")`, and verify parent->child lineage via `library_get`.
4. **`knowledge_and_folders` (free read-only):** Check `library_folders(action="list")`, `queue_jobs`, `knowledge_list(category="matrix")`, and read `matrix/image-models`.

Total real cloud spend across the entire benchmark: **$0.0752** (`$0.0376` per model: `$0.0336` Nano Banana 2.1 `1K` + `$0.004` Recraft Crisp upscale).

## 2. Quantitative Results

| Metric | Qwen4-35B-A3B (`qwen4_q5`) | Mistral 5 Nano (`mistral5_infernix`) |
|---|---:|---:|
| Backend | Seppia `v0.8.2` | Infernix `2026.12.29.1` |
| Model load time | 36.03 s | **16.55 s** |
| Peak VRAM with Vividia Pro open | 31,490 MiB | 31,474 MiB |
| Completion rate | **4 / 4 (`Status.FINAL`)** | **4 / 4 (`Status.FINAL`)** |
| Total task wall time (all 4 tasks) | **78.88 s** | 106.45 s |
| Avg decode speed (range) | **463.0 - 545.4 tok/s** | 242.6 - 265.5 tok/s |
| Total agent steps | **29** | 31 |
| Total tool calls | **41** | 53 |
| Total Vividia sub-tool calls | **28** | 34 |
| Tool / Vividia errors | 1 (self-corrected) | **0** |
| Total prompt tokens | **596,429** | 747,355 |
| Total cached tokens | 505,608 (**84.77%**) | 636,772 (**85.20%**) |
| Total completion tokens | 9,677 | **9,405** |
| Total paid calls executed | 2 (`$0.0376`) | 2 (`$0.0376`) |

### Per-Task Breakdown

| Task | Qwen4 wall / steps / tools / errs | Mistral wall / steps / tools / errs |
|---|---:|---:|
| `discovery` | **7.50 s** / 6 / 8 / 1 | 11.78 s / **4** / **7** / **0** |
| `paint_and_relight_vision` | **26.44 s** / **8** / **13** / 0 | 31.00 s / 12 / 19 / 0 |
| `paid_generate_qa_upscale` | **41.19 s** / 12 / **16** / 0 | 54.47 s / 12 / 22 / 0 |
| `knowledge_and_folders` | **3.75 s** / 3 / **4** / 0 | 9.20 s / 3 / 5 / 0 |

*(Cloud generation + upscale accounted for ~28.3 s of Qwen4's and ~29.1 s of Mistral's `paid_generate_qa_upscale` wall time.)*

## 3. Qualitative & Visual Assessment

All returned images were inspected directly outside the model loop:

- **Paint Studio (`1280x720`):**
  - **Qwen4** aligned the text cleanly on the first attempt (`transform` with `align="centerH"`), drew a slight ellipse (`280x240`), left white text without a dark stroke, and honestly critiqued both details (moderate white-on-orange contrast and slightly oval sun) in its visual report.
  - **Mistral 5 Nano** drew a true `180x180` circle and proactively added a dark indigo outline (`strokeWidth: 2, strokeColor: "#1e1b4b"`) for stronger readability. Its initial text placement (`x=240, w=800`) landed visibly off-center left; after calling `paint_state(look=true)`, it **spotted the alignment flaw visually**, corrected it with `transform(align="centerH")`, and re-verified with a second `paint_state(look=true)`.
- **3D Lighting Sphere (`two_tone` preset):**
  - Both models created and visually inspected the local lighting sphere and accurately described the split violet-left (`#9b66ff`) / warm-cream-right (`#ffd8a8`) lighting, dark lower-center wedge shadow, and matching floor pools.
- **Paid Generation + VLM QA + Curation + Upscale:**
  - Both models independently respected the `$0.06` cap by rejecting `nb2` (`$0.067`) in favor of `nb21` (`$0.0336` at `1K`), ran `generate(dryRun=true)` first, executed exactly 1 generation + 1 Recraft Crisp upscale (`$0.004`, `1376x768 -> 4096x2286`), renamed/curated the parent record, and verified parent->child lineage (`family size: 2`).
  - Both produced strong nocturnal-study illustrations containing all 4 requested elements and automatically received the upscaled `.webp` via `library_get` vision handoff.
  - **Qwen4** gave a thorough, natural QA critique (spine/manuscript gibberish, chunky talons). **Mistral 5 Nano** caught slightly sharper prompt-adherence nuances (owl reads fairly large relative to "small", lamp bulb emits warm yellow-white light beneath a green shade, polished digital rather than strongly painterly finish).
- **Tool Hygiene:**
  - **Mistral 5 Nano** achieved **0 errors across 34 Vividia calls**, read `guides/paint-studio` before painting, and checked `image_upscale(action="list_models")` before upscaling. However, it re-read `vividia_guide` across tasks and called `view_image` twice on already-attached `paint_state` previews (redundant prompt/vision tokens).
  - **Qwen4** had **1 minor error** (`model_guide(model="nb2")` missing `section="image"`, fixed immediately on the next step), reused fewer redundant calls, and finished all 4 tasks **26% faster** due to ~2x higher decode speed on Seppia.

## 4. Findings on Marvin's Vividia Integration

1. **Overall integration works reliably end-to-end:** Detached auto-start (`3.83 s`), live `tools/list` (55 tools), `tool_schema`, read/write routing, Paint Studio, 3D lighting sphere, cloud generation, curation, Recraft Crisp upscale, lineage verification, and automatic VLM vision handoff (both `.jpg` from `media_look`/`paint_state`/`image_relight` and `.webp` from `library_get`) all worked on the first live run.
2. **Read-only sub-action gaps worth tightening later:** Two strictly free, non-mutating calls went through `vividia_action` (`Risk.WRITE`) instead of `vividia_read` (`Risk.SAFE`):
   - `generate` with `dryRun: true`
   - `image_upscale` / `image_inpaint` / `image_outpaint` with `action: "list_models"` (and `image_relight` with `action: "list_spheres"`)
   In `supervised` mode, classifying those read-only sub-actions in `READ_ONLY_SUBACTIONS` (plus a `dryRun=True` check for `generate`) would avoid unnecessary confirmation prompts.
3. **Minor guidance tweak for vision tools:** Adding a short note in `vividia_read` that returned images are *already* attached (so the model does not need to call `view_image` on the temp file path) would avoid Mistral's redundant `view_image` calls.
4. **Large read payloads:** `vividia_guide` (`25.8 KB`) and `models_list` (`36.7 KB`) are large but prefix caching handled them efficiently (**84.8% - 85.2%** overall cache hit rate on both engines).

## 5. Practical Recommendation

- **Qwen4-35B-A3B (`qwen4_q5` on Seppia):** Best default for **fast interactive Vividia sessions** (~2x faster decode, 26% shorter wall time, leaner tool-call count, strong vision honesty, slightly longer cold load).
- **Mistral 5 Nano (`mistral5_infernix` on Infernix `2026.12.29.1`):** Best choice for **careful multi-step studio workflows and visual self-correction** (2.2x faster model load, 0/34 tool errors, stronger proactive schema/guide checks, caught and fixed off-center Paint text visually, sharper QA critique).
