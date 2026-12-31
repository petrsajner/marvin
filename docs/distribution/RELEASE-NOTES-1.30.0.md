## Marvin 1.30.0 — Infernix `2026.12.29.1`, Local Assistant API & Vividia Integration

### Highlights

- **Infernix `windows-2026.12.29.1` Runtime Upgrade:**
  - Upgraded the pinned Infernix engine and SHA-256 verification (plus the bundled offline archive in the Full installer) for **Mistral 5 Nano (`mistral5_infernix`)** and **Qwen3.8-27B NVFP4 (`qwen27b_infernix`)** on RTX 50-series GPUs.
  - Validated against the 2026-12-30 RTX 5090 evaluation (`docs/design/2026-12-30-infernix-2026-12-29-evaluation.md`).
- **Local Assistant Discovery & Request Queuing (`GET /api/assistant`, `--pending-timeout-ms 3600000`):**
  - Exposes the running model's OpenAI-compatible address, context size, vision capability, and thinking/sampling presets (`marvin.assistant/1`) so companion local programs (such as GoPrevis) can connect to Marvin without duplicating engine configuration.
  - Extends Infernix's pending request timeout to 1 hour (`--pending-timeout-ms 3600000`) so local companion requests wait cleanly for their turn on the single GPU.
- **Opt-In Local Vividia / Vividia Pro Integration (`Settings > Behavior`):**
  - Dedicated first-party loopback bridge client (`harness/vividia.py`, `harness/tools/vividia.py`) — off by default, not a general MCP host.
  - Exposes two fixed-schema tools (`vividia_read` at `Risk.SAFE`, also available in `run_tool_script`, and `vividia_action` at `Risk.WRITE` for confirmation-gated mutations and paid cloud runs) to preserve KV-cache prefix stability.
  - Includes parallel bridge port discovery, optional detached auto-start, abortable long requests (`abort_flag`), on-demand tool/schema inspection (`list_tools` / `tool_schema`), transparent session recovery on HTTP 404 (`-32001`), and automatic visual image handoff into `ctx.pending_images`.
  - Adds a dedicated **Vividia** section under **Settings > Behavior** with Czech translations.
- **Codebase Cleanup:**
  - Removed retired Strata/PolyStrata runtime code, stale release logs, and obsolete files.

### Downloads

- **`Marvin-Setup-Full.exe`** — self-contained installer (private Python 3.12, locked packages, `llama.cpp b12974`, preinstalled Seppia `0.8.2 cu134`, offline Infernix `2026.12.29.1`, offline WebView2).
- **`Marvin-Setup-Minimal.exe`** — lightweight installer (requires 64-bit Python 3.12).
