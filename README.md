# Marvin — local AI harness

Your local AI companion — a brain the size of a planet that never leaves your machine.

A harness for local work with **Qwen4-35B-A3B**, **Qwen3.8-27B**, **Bonsai 2.5 27B**, and **Mistral 5 Nano** on NVIDIA GPUs. Model inference, projects, memories and chats stay local.
When you use web or research tools, the app makes ordinary internet requests to
the selected websites and search services.

The UI language is **English by default**; the installer offers a language choice
(English / Czech) and the app can be switched at runtime in Settings.

## Download for Windows

- **[Full installer — recommended for a new PC](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Setup-Full.exe)** — includes private Python and the inference runtime.
- **[Minimal installer](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Setup-Minimal.exe)** — requires 64-bit Python 3.12 already installed.

Model weights are downloaded during setup. See the [latest release](https://github.com/petrsajner/marvin/releases/latest) for release notes and checksums.

## User manuals

- [English user manual (PDF)](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Manual-EN.pdf)
- [Czech user manual (PDF)](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Manual-CS.pdf)

Both manuals are also installed with the application and can be opened from
**Settings > Help and manuals**.

## Workspace preview

![Marvin workspace with an example English conversation](docs/images/Marvin-Workspace.jpg)

Example workspace with demonstration content.

## Permanent product boundaries

The following are **explicit non-goals and will not be added**. Marvin is a
personal, single-user Windows tool with a web-first interface and one local model:

- No language-server or LSP distribution layer. The built-in lightweight symbol
  index is the intended solution.
- No persistent interactive terminal as a primary workflow. Shell tools remain a backup.
- No parallel model agents, subagents, or multi-model orchestration.
- No one-million-token context profiles. Context stays within practical local GPU profiles.
- No general plugin host, MCP ecosystem, or broad integration framework.

These are product decisions, not postponed roadmap items.

## Features

- 💬 **General chat** and a **coding agent** (file read/write, shell, search)
- 📁 **Workspace (project folder)** — pick a directory in the web UI; Qwen reads and
  writes directly on disk, so you never upload source documents into the chat.
  Last used folder is remembered.
- 🖼️ **Image analysis** — native vision (mmproj), including screenshots
- 🖱️ **Computer control** — screenshot → clicking, typing, keys (pyautogui + mss)
- 🔀 **Switchable models** — **Qwen4-35B-A3B** (`UD-IQ4_XS` for 12–96 GB GPUs and `UD-Q5_K_M` for 24–96 GB GPUs on **Seppia** + Tree-DFlash2, hybrid MoE up to **446 / 863 tok/s** with 256k Q8), **Mistral 5 Nano 95B-A7B** (58.6 GB lossless MXFP4 experts + FP8/BF16 dense + built-in MTP + vision on **Infernix** for 24/32 GB+ RTX 50-series & 64 GB RAM, up to **265 tok/s** and 256k Q8), Qwen3.8-27B (Q2/IQ3/Q4/Q5 on `llama.cpp`, plus NVFP4 via Infernix on RTX 50-series), and **Bonsai 2.5 27B Ternary** (8.6 GB on `llama.cpp`, 2× context & faster agentic coding on 12–16 GB GPUs alongside Q2 for cleaner Czech prose)
- 🎚️ **KV cache precision** — Q8 by default, with optional F16/BF16 on 32 GB+ cards and compact Q4 profiles on 12–16 GB cards
- 🧠 **Adaptive thinking (`auto` / deep / balanced / light / off)** — mode-adaptive reasoning effort (prevents Qwen4 and Mistral 5 overthinking in chat/writing while keeping deep thinking for research/coding; switchable anytime)
- 🛡️ **Three autonomy levels** — supervised / semi / auto (switchable anytime);
  read-only commands (`ls`, `cat`, `grep`, `git log`…) need no confirmation even
  in supervised mode
- 🖥️ **Web-first workspace** with a terminal fallback (127.0.0.1 only)
  — compact grouped sidebar; web UI: Ctrl+Enter sends, errors render in the chat
- 💾 **Session history** — JSONL persistence, images stored on disk
- ↩️ **Restore point per task** — atomic patching, a change overview and one-click
  revert of all files
- ⏱️ **Long-running background operations** — streaming output, timeout, stdin and
  process-tree termination
- 🧭 **Automatic project & context overview** — repo snapshot, pinned files and live
  context usage
- 📋 **Visible persistent task plan** — goal, steps, validation results and diff-review
  state survive restart and context compression
- 🧩 **Hierarchical project guidance** — `AGENTS.md`, `QWEN.md` and `CLAUDE.md`
  are applied automatically from project root to the active file
- 🔎 **Fast repository search** — ripgrep-backed literal/regex search and file globs
- 🎙️ **Dictation (opt-in)** — speak instead of typing, in Czech or English. Runs
  on the processor with whisper.cpp; the text lands in the prompt box for you to
  check, and nothing is ever sent by voice alone.
- 🪟 **Window-aware computer control** — lists the open windows, photographs one by
  name even while another program covers it, and brings it to the front before
  sending keys.
- 🧲 **Semantic search (opt-in)** — meaning-based retrieval over project files and
  past conversations, Czech and English, hybrid with keyword FTS5; a small
  CPU-only embedding model serves it without touching the GPU
- ✅ **Project validation profiles** — auto-detected test/lint/typecheck/build commands,
  optionally customized in `.qwen/project.yaml`
- 🌐 **Isolated browser session** — headless Edge with DOM refs, fill/click/keys,
  select/hover/scroll, upload/download, responsive viewports, console/network log
  and screenshots fed directly to Qwen vision
- 🧭 **Multi-language code navigation** — declarations, document symbols and fast
  whole-word references for Python, JS/TS, Rust, Go, C/C++, C#, Java and Kotlin
- 🌿 **Chat management** — retry, edit last prompt, undo round, forks, search and
  export/import
- 🧭 **Live steering** — a follow-up message redirects the in-progress answer once
  the current sentence finishes
- 📌 **Pinned files** — selected instructions or architecture stay in the context of
  that particular chat
- 🧭 **Capability catalogue** — "What can I ask for?" beside Attach lists what
  Marvin can do as requests with ready examples, marks what the current work mode
  offers, and switches mode when a capability needs another one
- 🆘 **Advice when something fails** — a failed task, tool or project check stays
  in the conversation with a concrete next step where one is known, and otherwise
  offers to hand the error to the model
- 🧰 **Optional skills** — the model sees a short catalog and loads a full SKILL.md
  only when needed
- 🎬 **Local Vividia / Vividia Pro integration (opt-in)** — off by default under
  **Settings > Behavior**. Connects directly to the running Vividia or Vividia
  Pro local bridge with two fixed-schema tools (`vividia_read` at safe read-only
  risk and `vividia_action` at write/paid risk), on-demand schema lookup, and
  automatic visual image handoff into Marvin's vision turn.
- 🎛️ **Separate work modes** — Discussion, Research, Writing, Development and
  Computer, each with its own prompt and tools
- 🌐 **UI language switching** — English base, Czech available (installer choice or
  the Settings dropdown; applies without losing the session)

## Interface

The 1.6 workspace keeps project and chat navigation on the left, a persistent
conversation/composer in the center, and Results, Progress and Context on the
right. Settings have their own categorized dialog. Work modes retain their order:
Discussion, Research, Writing, Development, Computer.

- **Attach**, drag/drop and clipboard paste accept multiple images and documents.
  Real thumbnails remain in both the draft and sent message.
- **Clarify now / After completion** routes messages to steering or a durable queue.
- Refreshing the browser reconnects to the same run; Stop works during reasoning,
  tool preparation and transport waits. Drafts and partial answers are preserved.
- Result previews, exports, named restore points and portable project archives are
  available from the UI. Accepted decisions retain links to their source chats.
- PDF page vision, DOCX edits that preserve structure, and spreadsheet/page ranges
  extend the existing document tools.

## Architecture

```text
Desktop WebView2 / browser
       |
Static React + TypeScript workspace (ui_dist)
       | HTTP actions + replayable server events
Local FastAPI / ApplicationService
       | one model worker; immutable run configuration
Agent + existing tools + JSONL sessions / SQLite indexes
       |
llama.cpp (one selected local model)
```

The model worker belongs to the application, not to a browser connection or the
selected chat. Identified requests avoid duplicate submissions. Message events,
queue state and partial text survive reconnects. Indexes update incrementally.
Context summaries use the work mode and process every input segment.

Python remains the backend and Windows/Python 3.12 package versions are locked in
`requirements-windows-py312.lock`. Node.js is needed only by source developers to
build the frontend; the installer ships the compiled assets. The Gradio surface
was removed in 1.16.0 along with the `gradio` dependency; the React workspace is
the only interface.

For a detailed technical specification of the application service, UI/UX components,
and harness intelligence, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Installation (one time)

For a Windows installer distribution, see the [English installation guide](docs/distribution/INSTALL-EN.md)
or [Czech installation guide](docs/distribution/INSTALL-CS.md). Each release publishes
both installers, both PDF manuals and a SHA-256 checksum file. Model weights are
downloaded during setup or restored from the separate `QwenHarness-Offline-Backup`
directory; no personal data is included in the distribution.

Release packaging after `installer/release.bat`: run `scripts/package_distribution.ps1`,
which stages the published assets under their release names and writes their checksums.
Validate the staged assets and a clean Python dependency restore with
`python tests/check_distribution.py --backup <backup-directory>`.

**Minimal installer prerequisite:** install 64-bit **Python 3.12** from
[python.org](https://www.python.org/downloads/release/python-31210/) and enable
**Add Python to PATH** in its installer. Marvin creates its own virtual
environment. **Full** instead includes a private Python runtime, locked packages
and llama.cpp/CUDA libraries, creates its venv locally and never changes system
Python or PATH. Both variants download models; the NVIDIA driver is user-managed.

```bash
py -3.12 -m venv .venv
.venv/Scripts/python scripts/setup_env.py --model auto
npm --prefix frontend ci
npm --prefix frontend run build
```

Prepares the locked Python dependencies, validated llama.cpp CUDA binaries and
models appropriate for the detected GPU. Download size depends on the selection.
Optional models (Qwen4-35B-A3B, Bonsai 2.5, Qwen3.8-27B NVFP4, and Mistral 5 Nano)
are downloaded when selected in the application or installer wizard.

### Infernix (NVIDIA RTX 50-series / Blackwell)

On NVIDIA RTX 50-series (Blackwell, `sm_120+`, driver 580+) GPUs, Marvin offers
two opt-in **Infernix (`2026.12.29.1`)** models:

- **Mistral 5 Nano · Infernix** (58.6 GB single artifact with native MXFP4 experts, FP8/BF16 dense weights, built-in vision and MTP; 24/32 GB+ VRAM and 64 GB+ RAM):
  - **32 GB (`dense8`, default):** 13.9 s load, 6,354 tok/s 245k prefill (39.1 s), 0.14 s warm follow-up, 165 tok/s 245k decode, 225/228/297 tok/s prose/code/JSON, 28.4 GiB VRAM Δ, ~38.5 GiB steady RSS.
  - **32 GB (`BF16 dense` / `exact`, same files):** 12.0 s load, 4,262 tok/s prefill, 0.14 s warm follow-up, 164 tok/s 245k decode, 100% unquantized dense weights.
  - **24 GB (`dense8`):** 11.9 s load, 6,341 tok/s 245k prefill (39.4 s), 0.21 s warm follow-up, 20.5 GiB VRAM Δ, ~39.6 GiB steady RSS.
  - See the [2026-12-24 Mistral 5 Nano evaluation](docs/design/2026-12-24-mistral5-nano-evaluation.md) and [2026-12-30 Infernix `2026.12.29.1` evaluation](docs/design/2026-12-30-infernix-2026-12-29-evaluation.md).
- **Qwen 3.8 27B · NVFP4 (Infernix)** (22.2 GB, 24 GB+ VRAM, ~184–448 tok/s with DFlash2, 6.6 s load, 8.6 GiB RAM). See the [2026-11-22 engine evaluation](docs/design/2026-11-22-inference-engine-evaluation.md).

On older NVIDIA GPUs (RTX 20/30/40 series), these entries remain visible as disabled
(greyed-out) items in the model picker with a Blackwell hardware notice, while every
`llama.cpp` (Q2/Bonsai 2.5/IQ3/Q4/Q5) and Seppia (`Qwen4-35B-A3B`) model stays fully supported.
Saved selections of the retired `Qwen3.8-Flash-Next` entries migrate automatically (`flash_next_infernix` → `mistral5_infernix`, `flash_next_strata` → `qwen4_q5`, `flash_next_strata_iq2` → `qwen4_iq4`).

## Running

```bash
# 1) inference server (llama-server, ~10 s to load)
.venv/Scripts/python scripts/server.py start          # default model (q5 + Q8 KV)
.venv/Scripts/python scripts/server.py start q5       # or q5 directly
.venv/Scripts/python scripts/server.py start qwen4_q5           # Qwen4-35B-A3B Q5 on Seppia (RTX 30/40/50)
.venv/Scripts/python scripts/server.py start qwen27b_infernix   # Qwen3.8-27B NVFP4 on Infernix (RTX 50-series)
.venv/Scripts/python scripts/server.py start mistral5_infernix  # Mistral 5 Nano 95B-A7B on Infernix (RTX 50-series)

# 2a) terminal UI
.venv/Scripts/python tui.py

# 2b) workspace → http://127.0.0.1:7860
.venv/Scripts/python marvin_web.py
```

The server can also be controlled from the TUI (`/server start|stop|status`) and
from the workspace (buttons).

## Desktop app (Windows)

**`launcher/launcher_app.py`** — the native window Marvin.exe wraps, with the full
lifecycle:

```bash
.venv/Scripts/pythonw launcher/launcher_app.py   # no console (for shortcuts)
.venv/Scripts/python launcher/launcher_app.py    # with a diagnostic console
```

- **START**: automatically starts llama-server (if not running) + the web UI and
  opens a native window (WebView2). Missing WebView2 is prepared automatically during installation or startup: Full includes it offline, Minimal downloads it when needed. No separate WebView2 installation is required. Other missing environment components open the setup workflow.
- **END**: closing the window stops the web UI **and llama-server** and frees VRAM
  (verified: 28 GB → 3.4 GB). Fallback without pywebview: system browser.

### Installer (Setup.exe)

```bash
installer/build_installer.bat     # builds dist/Marvin-Setup-<version>.exe
```

- Installs into `%LOCALAPPDATA%\QwenHarness` (no admin rights), Start Menu +
  optional desktop icon, standard Windows uninstall
- **Language choice during setup** — English is the default; the wizard also offers
  Czech. The selected language is written to `runtime\ui-language.txt` and the app
  starts in it. You can switch later in the web UI (Settings → Appearance and language).
- **First launch** (via the `run_app.bat` shortcut) automatically: creates the venv,
  downloads dependencies, llama.cpp (~540 MB) and models (~59 GiB) — afterwards it
  just opens the app. Minimal requires Python 3.12 to be installed; it does not
  contain Python.
- **Offline backup** in Settings & help copies the already downloaded files from
  `runtime\models` and `runtime\llama` plus the installed packages from `.venv`,
  without downloading them again, and writes a SHA-256 manifest. On another
  computer, install Python 3.12 and run the Setup.exe stored inside the backup.
  The installer detects `manifest.json` beside itself and keeps it as a local
  fallback. You can also place
  the backup beside Setup.exe as `QwenHarness-Offline-Backup` or run **Set up from
  offline backup** from the Start Menu. Normal setup uses the standard internet
  sources first and restores only a component that cannot be obtained online.
  The explicit offline command restores the backup immediately.
- On updates, a changed `requirements.txt` is detected automatically and only the
  needed Python packages are installed; models and other runtime data are not
  re-downloaded.
- Note: uninstall leaves downloaded models and sessions
  (`%LOCALAPPDATA%\QwenHarness\runtime`, `\sessions`) — delete manually if you wish.

## TUI commands

```
/ws [path]              show/set the project folder (workspace)
/model q2|q3|q4|q5|qwen4_q5|mistral5_infernix  switch model (server restart)
/work <mode>            discussion | research | writing | development | computer
/mode chat|agent|computer     compatibility shortcut
/autonomy supervised|semi|auto   autonomy level
/thinking auto|xhigh|medium|low|off   model reasoning depth
/memory                 show persistent memory (global + mode + project)
/img <path>             attach an image to the next message
/screenshot             attach a screen capture
/new /sessions /load <id>   session management
/server status|start|stop    llama-server management
```

## Work modes

| Work mode | Tools | Use for |
|---|---|---|
| `discussion` | memory, web, project documents | everyday chat, ideas and discussion without coding rules |
| `research` | web, documents, research ledger | research with all sources and a mandatory final synthesis |
| `writing` | documents, patch, checkpoint and rollback | scripts, articles, reports and text revisions |
| `development` | patch, Git, shell, tests, repo snapshot | coding agent |
| `computer` | development + screenshot and GUI tools | computer control |

Every conversation remembers its own work mode. A project can hold any number of
conversations in different modes and remembers its default mode for new chats.

### Three layers of memory

Every chat receives three memory documents relevant to it in its system prompt:

1. `memory/GLOBAL.md` — shared preferences and facts for all kinds of work and projects.
2. Memory of the active work mode — shared across projects of the same type. The
   original `memory/MEMORY.md` is kept as the Development mode memory; the others
   live in `memory/modes/`.
3. `<project>/QWEN_MEMORY.md` — facts and decisions valid only for that project.

The model stores new information via `save_memory` with an explicit scope:
`global`, `mode` or `project`. Switching chats automatically switches the mode and
project layers too.

### Research mode

- `web_search`, `web_fetch` and local documents are written to a persistent `research.json`.
- Sources are not filtered or ranked by origin or assumed trustworthiness.
- Contradictory, negative, uncertain and minority claims must stay visible in the synthesis.
- A coverage check verifies that every loaded source ID appears in the conclusion.
- The complete ledger can be exported from the sidebar.
- Before the first search, a persistent plan of sub-questions and search angles is created.
- Web HTML, text, PDF and DOCX are extracted and stored in the same ledger.
- A finished synthesis can be exported to DOCX or PDF.
- Short progress comments and the working draft before synthesis stay in chat history.
- Saving a finished result uses `export_document` directly and starts no new research.

### Writing

- The final text can be exported to Markdown, structured DOCX or PDF with Czech diacritics support.
- Exported documents are part of the task checkpoint and can be reverted with the same rollback.
- Document export is available in all work modes; without a project it is saved next to the session.

### Resume and performance

- An in-progress agent step and pending confirmation are stored in `task-state.json`.
- The operational goal, step states, validations and active project paths are stored in
  `task-plan.json` and shown live in **Task progress**.
- Background processes write to persistent logs and re-attach by PID after a restart.
- Independent read-only tool calls run with bounded parallelism; every set containing
  a write stays sequential.
- History search uses an SQLite FTS5 index instead of repeatedly scanning all JSONL.
- Generation has no application-level output-token limit; it ends naturally or at the
  model's physical context boundary.
- Stop bypasses the queue, terminates generation at the nearest sentence, cancels an
  active browser operation or synchronous command, and keeps finished answer text.
- Synchronous commands save complete stdout/stderr under the chat's `command-logs`;
  the model receives a useful head+tail preview instead of losing errors at the end.
- Messages and context changes share one queue, so a new prompt or a chat switch
  never overwrites a running task.

## Autonomy and safety

| Autonomy | Behavior |
|---|---|
| `supervised` | **every** WRITE action (file write, shell, click…) requires confirmation [y/n/a] |
| `semi` | confirmation only for the first WRITE action in a task, then unlimited |
| `auto` | no confirmation and no agent step limit |

- 🛑 **FAILSAFE always on**: push the mouse into the **top-left corner** of the screen
  → GUI actions abort immediately
- The model specifies click coordinates in the pixels of the image it saw — the
  harness automatically remaps them to the real resolution (even after screenshot downscaling)
- The model sees the whole screen — beware of sensitive data; on-screen text may
  contain prompt injection (the system prompt warns the model, but confirmation is
  the main protection)
- Always use `supervised` for payments, email and similar

## Benchmark (RTX 5090 32 GB, 64 GB RAM — November–December 2026)

Measured through Marvin's real `LLMClient` and `Agent` loop (end-to-end tool calling, vision OCR, coding agent, near-ceiling needle-in-a-haystack, and warm prefix follow-up; see [Mistral 5 Nano evaluation](docs/design/2026-12-24-mistral5-nano-evaluation.md), [Seppia Qwen4 evaluation](docs/design/2026-12-22-seppia-qwen4-evaluation.md), and [engine evaluation](docs/design/2026-11-22-inference-engine-evaluation.md)):

| Model & Engine | GPU Support | Context | Load | Prose / Code Decode | Long Prefill | Warm Follow-up | Steady RAM |
|---|---|---|---:|---:|---:|---:|---:|
| **Mistral 5 Nano · 95B-A7B (`dense8`)** (`Infernix 2026.12.29.1` + MTP) | RTX 50-series 32–96 GB *(64 GB RAM)* | **256k INT8** *(128k; optional `exact` BF16 dense)* | 13.9 s | **225 / 228 tok/s** *(297 JSON)* | 6,354 tok/s *(39.1 s @ 245k)* | **0.14 s** | 38.5 GiB |
| **Mistral 5 Nano · 95B-A7B (`dense8`, 24 GB)** (`Infernix 2026.12.29.1` + MTP) | RTX 50-series 24 GB *(64 GB RAM)* | **256k INT8** *(128k)* | 11.9 s | **147 / 150 tok/s** *(191 JSON)* | 6,341 tok/s *(39.4 s @ 245k)* | **0.21 s** | 39.6 GiB |
| **Qwen4-35B-A3B · UD-Q5_K_M** (`Seppia 0.8.2` + DFlash2) | RTX 30/40/50 24–96 GB | **256k Q8** *(192k / 128k)* | 12.0 s | **402 / 789 tok/s** | 21,018 tok/s *(11.7 s @ 248k)* | **0.10 s** | **16.3 GiB** |
| **Qwen4-35B-A3B · UD-IQ4_XS** (`Seppia 0.8.2` + DFlash2) | RTX 30/40/50 12–96 GB | **256k Q8 / BF16** *(16–24 GB: 256k Q8; 12 GB: 128k Q8)* | 10.2 s | **425 / 864 tok/s** | **25,950 tok/s** *(9.5 s @ 247k)* | **0.06 s** | **14.7 GiB** |
| **Qwen3.8-27B · NVFP4** (`Infernix 2026.12.29.1` + DFlash2) | RTX 50-series (Blackwell) | **256k INT8** *(24 GB: 64k INT8 / 128k NVFP4)* | **5.6 s** | **230 / 490 tok/s** *(749 JSON)* | 5,240 tok/s | **0.08 s** | **7.6 GiB** |
| **Qwen3.8-27B · Q5_K_M + MTP** (`llama.cpp b12974`) | All NVIDIA 24–96 GB | 192k Q8 *(128k; F16 128k / 96k)* | 22.9 s | 113 / 150 tok/s | 1,477 tok/s | 0.72 s | 27.7 GiB |
| **Bonsai 2.5 27B · Ternary Q2_0** (`llama.cpp b12974`) | All NVIDIA 12–96 GB | 64k Q8 / 128k Q4 *(12 GB)*; 256k Q4 *(16 GB)* | **4.6 s** | 111 / 111 tok/s | 3,177 tok/s | — | 17.3 GiB |
| **Qwen3.8-27B · Q2_K_XL** (`llama.cpp b12974`) | All NVIDIA 12–96 GB | 32k Q8 / 64k Q4 *(12 GB)*; 192k Q4 *(16 GB)* | ~10–35 s | 95 / 96 tok/s | 2,894 tok/s | — | 20.4 GiB |
| **Qwen3.8-27B · Q4_K_M / Q5_K_M** (`llama.cpp`, plain) | All NVIDIA 12–96 GB | Q8 256k / 192k *(F16 128k / 96k)* | ~20 s | ~70–82 tok/s | ~1,400 tok/s | 0.72 s | ~26 GiB |

Custom benchmark: `.venv/Scripts/python scripts/bench.py [--model q5]`.

## Tests

```bash
.venv/Scripts/python tests/test_core.py     # core unit tests (no GPU)
.venv/Scripts/python tests/e2e_smoke.py     # E2E: chat + tool calling + vision (GPU)
.venv/Scripts/python tests/e2e_model_switch.py      # E2E: Q4 → Q5 background switch
.venv/Scripts/python tests/e2e_coding_workflow.py   # E2E: patch → test → rollback
.venv/Scripts/python tests/e2e_research_workflow.py # E2E: contradictory sources → synthesis
.venv/Scripts/python tests/e2e_document_export.py   # E2E: research result → PDF without new searching
.venv/Scripts/python tests/e2e_browser_workflow.py  # E2E: Edge DOM + console + screenshot
.venv/Scripts/python tests/e2e_browser_agent.py     # GPU E2E: Qwen autonomously tests a page
```

## Coding workflow

- Dynamic project context is assembled only for the current request; stale repo maps,
  pins and helper catalogs do not accumulate in chat history.
- Project guidance is discovered hierarchically from `AGENTS.md`, `QWEN.md` and
  `CLAUDE.md` files relevant to the files being inspected or changed.
- `search_files` uses ripgrep when available and supports literal/regex search;
  `find_files` provides project globs.
- `semantic_search` (opt-in in Settings) retrieves project files and past
  conversations by meaning — Czech and English, paraphrases included — hybridized
  with the keyword index. It runs a small pinned bge-m3 embedding model on a
  dedicated CPU-only llama-server sidecar; the GPU is untouched. See
  [semantic search](docs/design/semantic-search.md).
- `find_symbol`, `document_symbols` and `find_references` provide structured
  multi-language code navigation without loading whole files into context.
- Web applications can be opened in a separate headless Edge session. The agent uses
  semantic element refs, DOM text, console/network diagnostics and vision screenshots;
  it never needs to control the user's normal browser window.
- The agent edits existing files via `apply_patch`; a persistent checkpoint is taken
  before the first change.
- The sidebar shows a human-friendly list of created/modified files and offers a
  one-click revert of the whole task.
- `start_project_check` automatically finds the project's main test command and runs
  it as a long operation.
- **Check detection** covers the common layouts: `tests/test_core.py`, a `tests/`
  directory, and `test_*.py` modules kept in the project root. The stdlib
  `unittest` runner is used by default; pytest only when the project configures it
  (`pytest.ini`, `conftest.py`, `[tool.pytest]`) **and** the interpreter can import
  it. Lint and type checks are offered only when their tool is installed, so a
  detected check never fails just by starting.
- **Project status** in the Progress panel lists the detected checks before the
  first run, runs them all without the model, and keeps the result per project in
  `.qwen/check-status.json`. "Fix failures with agent" opens a Development chat in
  that project and lets the agent repair the failures.
- **Restore points** can be inspected: each one shows what changed in the workspace
  since it was taken, and every file opens in the diff viewer.
- A project can define named checks in `.qwen/project.yaml`:

```yaml
checks:
  - id: tests
    label: Full test suite
    command: npm test
    shell: powershell
    kind: test
    timeout: 900
    primary: true
```
- Structured Git tools operate only on the current task's files unless paths are
  given explicitly.
- **Optional task auto-commit**: enable "Commit each finished task automatically" in
  the project dialog and every successfully completed development/computer task commits
  its own changed files locally (subject from the task goal, body from the final summary,
  trailer linking back to the chat). Off by default; never pushes.
- Technical diff, process output and a repo map are available to the agent; the main
  user interface stays chat-based.

## Configuration (`config.yaml`)

- `server.extra_args` — additional verified llama-server flags
- `agent.max_steps`, `semi_max_steps` (`0` = unlimited), `shell_timeout`
- `computer.screenshot_max_edge` — screenshot downscale (token savings)
- `models.*.ctx_size` — context size (watch VRAM)

## Using the model from another program

While Marvin runs, any program on this computer can use its model at the OpenAI-compatible
address `http://127.0.0.1:8080/v1`, without a key. `GET http://127.0.0.1:7860/api/assistant`
says what is running, so a program needs no knowledge of the model or its engine:

- `status` — `ready`, `loading`, `off` or `failed` (with `error`); `busy` — it is answering now
- `base_url` — where to send requests
- `model` — `id`, `name`, `context` in tokens, `vision`, `tools`, and `thinking`: for every
  level the model offers, the request fields that select it, ready to merge into the request

`POST /api/runtime/autostart` loads the last used model when `status` is `off`. The model
answers one request at a time; the others, Marvin's own included, wait for their turn.
Closing Marvin stops the model.

## Structure

```
frontend/         current React/TypeScript workspace source
harness/          application, agent, context, storage and runtime services
harness/tools/    built-in file, shell, browser, document and computer tools
launcher/         native WebView2 desktop launcher
skills/           bundled optional SKILL.md procedures
user-skills/      personal persistent skills (the installer never overwrites them)
scripts/          current setup, build, release, backup and benchmark helpers
tests/            current unit, service, browser and GPU verification
marvin_web.py     workspace and local API entry point
runtime/          llama.cpp + deliberately retained GGUF models (gitignored)
sessions/         development conversation history (gitignored)
```

## Notes

- The llama-server default port will change to 9931 in the future (currently 8080,
  see the notice in the log)
- An alternative to native engines is SGLang/vLLM under WSL2 (faster batching, more
  complex setup) — for desktop/computer-use on Windows, native `llama.cpp`, Seppia,
  and Infernix are the most stable path

## Measured model profiles

The [approved profile table and 55-case qualification](docs/design/profile-remeasurement-2026-09-15.md), [November 2026 engine evaluation](docs/design/2026-11-22-inference-engine-evaluation.md), [Seppia Qwen4 evaluation](docs/design/2026-12-22-seppia-qwen4-evaluation.md), [Mistral 5 Nano evaluation](docs/design/2026-12-24-mistral5-nano-evaluation.md), and [Infernix `2026.12.29.1` evaluation](docs/design/2026-12-30-infernix-2026-12-29-evaluation.md) include reusable JSON/CSV measurements, exact arguments, long-input coverage, and smaller-card (down to 12 GB VRAM) profiles. [Memory selection and recovery](docs/design/memory-profiles.md) documents the current behavior. Q8 is the default; F16/BF16 is optional on 32 GB-class GPUs.

Qwen3.8 Q4/Q5 additionally offer opt-in **MTP speculative variants** (e.g. "Q8 · 192k · MTP" or "Q8 · 256k · MTP") that generate about 2–3× faster through a pinned 1.4 GB MTP draft model (downloaded automatically on first start) at 1.9–2.8 GiB of extra VRAM. **Qwen4-35B-A3B** runs on **Seppia** (`0.8.2`, cu134) with **Tree-DFlash2 + Suffix** speculative decoding (790 MB companion drafter downloaded automatically, reaching 387–864 tok/s at 256k exact INT8/BF16 KV on 32 GB, and exact INT8 KV down to 12 GB). **Mistral 5 Nano 95B-A7B** runs on **Infernix** (`2026.12.29.1`) with built-in **MTP** speculative decoding on 24–96 GB RTX 50-series cards (64 GB RAM). Under memory pressure a session started on MTP first drops the draft at the same context, then lowers the context with MTP, then without. See [MTP profiles](docs/design/mtp-profiles.md).
