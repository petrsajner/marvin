## Marvin 1.30.1 — Vividia Read-Only Routing & Vision Handoff Refinement

### Highlights

- **Refined Vividia / Vividia Pro read-only routing (`harness/vividia.py`):**
  - Routes `generate(dryRun=true)` (strict boolean `True` only), `image_inpaint`, `image_outpaint`, and `image_upscale` with `action="list_models"`, and `image_relight` with `action="list_spheres"` through `vividia_read` (`Risk.SAFE`), avoiding unnecessary confirmation prompts in supervised mode.
  - Missing, `false`, or non-boolean `dryRun` values continue to require `vividia_action` (`Risk.WRITE`).
- **Avoids redundant `view_image` calls (`harness/tools/vividia.py`):**
  - Explicitly notes in both tool schemas and image-attachment messages that returned images (`media_look`, `paint_state(look=true)`, `library_get`, etc.) are already attached automatically for the next turn.
- **Live Vividia Pro evaluation recorded (`docs/design/2026-12-31-vividia-qwen4-vs-mistral5-evaluation.md`):**
  - Documents side-by-side RTX 5090 results comparing Qwen4-35B-A3B (`qwen4_q5` on Seppia `v0.8.2`) and Mistral 5 Nano (`mistral5_infernix` on Infernix `2026.12.29.1`) across free and paid Vividia Pro workflows.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, preinstalled Seppia `0.8.2 cu134`, offline Infernix `2026.12.29.1`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
