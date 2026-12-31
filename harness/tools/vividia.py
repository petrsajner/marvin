"""Gateway tools for controlling local Vividia and Vividia Pro.

Registered only when the owner enables Vividia in Settings -> Behavior, keeping
the tool schema deterministic (KV-cache friendly) while exposing all Vividia
bridge tools with clean read/write risk separation and automatic vision handoff.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from harness import vividia
from harness.i18n import t
from harness.safety import Risk
from harness.tools.base import AgentContext, Tool, ToolRegistry, spill_large_output


def _image_dir(ctx: AgentContext) -> Path:
    session_dir = getattr(getattr(ctx, "session", None), "dir", None)
    if session_dir:
        return Path(session_dir) / "vividia-images"
    return Path(tempfile.gettempdir()) / "marvin-vividia"


def _attach_images(ctx: AgentContext, images: list[Path]) -> str:
    if not images:
        return ""
    for path in images:
        if path not in ctx.pending_images:
            ctx.pending_images.append(path)
    names = ", ".join(path.name for path in images)
    return (
        f"\n[Visual image attached: {names} - you will see it on the next turn. "
        "Do not call view_image on the returned file path.]"
    )


def _first_sentence(text: str) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    idx = clean.find(". ")
    summary = clean[: idx + 1] if 0 < idx < 180 else clean
    return summary if len(summary) <= 180 else summary[:177] + "..."


class VividiaReadTool(Tool):
    name = "vividia_read"
    description = (
        "Inspect local Vividia or Vividia Pro (AI media studio: images, video, audio, 3D, "
        "Paint Studio, Mask Studio, Recipes, Starlight). Read-only and free.\n\n"
        "Recommended workflow:\n"
        "- Start with tool='vividia_guide' and tool='vividia_status'.\n"
        "- Discover tools with tool='list_tools' (optional arguments={'query': '...'}) "
        "and inspect exact parameters with tool='tool_schema' (arguments={'name': '<tool>'}).\n"
        "- Check 'models_list' and 'model_guide' (prompt rules and pricing) before paid jobs.\n"
        "- Visually inspect media with 'media_look' or 'paint_state' ({'look': true}); returned "
        "images (including from 'library_get') are already attached automatically for the next turn "
        "- do NOT call view_image on the returned file path.\n\n"
        "Read-only tools: vividiaguide/vividia_guide, vividia_status, knowledge_list, knowledge_get, "
        "project_list, library_list, library_get, media_look, styles_list, voices_list, models_list, "
        "panel_controls, model_guide, queue_jobs, transcript, paint_state, recipe_list, recipe_runs, "
        "recipe_state, starlight_browse, plus read-only sub-actions: generate(dryRun=true), "
        "library_folders(action='list'), image_tools(action='list_tools'), "
        "image_inpaint/image_outpaint/image_upscale(action='list_models'), "
        "image_relight(action='list_spheres'), mask_studio(action='state'), mesh3d_generate(action='list_modes')."
    )
    # Fix typo in description cleanly so the model only sees exact tool names.
    description = description.replace("vividiaguide/vividia_guide", "vividia_guide")
    parameters = {
        "tool": {
            "type": "string",
            "description": "Read-only Vividia tool name, or 'list_tools' / 'tool_schema'.",
        },
        "arguments": {
            "type": "object",
            "description": (
                "Optional JSON arguments for the Vividia tool (for example "
                "{'section': 'images', 'last': 20}, {'query': 'paint'} for list_tools, "
                "or {'name': 'generate'} for tool_schema)."
            ),
        },
        "product": {
            "type": "string",
            "enum": ["auto", "vividia", "vividia-pro"],
            "description": "Optional target app: 'auto' (default), 'vividia', or 'vividia-pro'.",
        },
    }
    required = ["tool"]
    risk = Risk.SAFE

    def run(
        self,
        ctx: AgentContext,
        tool: str,
        arguments: dict[str, Any] | None = None,
        product: str = "auto",
    ) -> str:
        if not vividia.enabled(ctx.cfg):
            return "ERROR: " + t("Vividia integration is switched off in settings.")
        clean_tool = str(tool or "").strip()
        args = arguments if isinstance(arguments, dict) else {}

        if clean_tool == "list_tools":
            try:
                resolved, tools = vividia.list_tools(
                    ctx.cfg,
                    product=product,
                    refresh=bool(args.get("refresh")),
                    abort_flag=ctx.abort_flag,
                )
            except vividia.VividiaError as exc:
                return f"ERROR: {exc}"
            query = str(args.get("query") or "").strip().lower()
            rows: list[str] = []
            for item in tools:
                name = str(item.get("name") or "")
                desc = str(item.get("description") or "")
                if query and query not in name.lower() and query not in desc.lower():
                    continue
                tag = "[read]" if vividia.is_read_only_call(name) else "[action]"
                rows.append(f"- {name} {tag}: {_first_sentence(desc)}")
            app_name = vividia.PRODUCTS[resolved]["name"]
            if not rows:
                return f"{app_name}: no tools matched query {query!r}."
            header = f"{app_name} tools ({len(rows)}):"
            return spill_large_output(header + "\n" + "\n".join(rows), ctx, self.name)

        if clean_tool == "tool_schema":
            target_name = str(args.get("name") or args.get("tool") or "").strip()
            if not target_name:
                return "ERROR: Pass arguments={'name': '<vividia_tool_name>'} for tool_schema."
            try:
                resolved, tools = vividia.list_tools(
                    ctx.cfg,
                    product=product,
                    refresh=bool(args.get("refresh")),
                    abort_flag=ctx.abort_flag,
                )
            except vividia.VividiaError as exc:
                return f"ERROR: {exc}"
            match = next((item for item in tools if item.get("name") == target_name), None)
            if match is None:
                return f"ERROR: No tool '{target_name}' in {vividia.PRODUCTS[resolved]['name']}."
            gateway = "vividia_read" if vividia.is_read_only_call(target_name) else "vividia_action"
            schema_text = json.dumps(match.get("inputSchema") or {}, ensure_ascii=False, indent=2)
            body = (
                f"Tool: {target_name} ({vividia.PRODUCTS[resolved]['name']})\n"
                f"Call via: {gateway} (note: read-only sub-actions such as list/state/list_modes/list_tools use vividia_read)\n"
                f"Description: {match.get('description') or ''}\n"
                f"Schema:\n{schema_text}"
            )
            return spill_large_output(body, ctx, self.name)

        if not vividia.is_read_only_call(clean_tool, args):
            return (
                f"ERROR: Tool '{clean_tool}' can modify Vividia state or spend cloud credits. "
                "Use vividia_action instead."
            )

        result = vividia.call_tool(
            ctx.cfg,
            clean_tool,
            args,
            product=product,
            read_only=True,
            image_dir=_image_dir(ctx),
            abort_flag=ctx.abort_flag,
        )
        if not result["ok"]:
            return f"ERROR: {result['error']}"
        output = result["text"] + _attach_images(ctx, result["images"])
        return spill_large_output(output, ctx, self.name)


class VividiaActionTool(Tool):
    name = "vividia_action"
    description = (
        "Run a mutating or paid tool in local Vividia or Vividia Pro (image/video/audio/3D "
        "generation, editing, Paint Studio, Mask Studio, library import/move/rename/folders/curate/"
        "trash, clip frame/trim/audio, characters/voices, project switch, queue cancel, knowledge notes, "
        "Recipes, and Starlight).\n\n"
        "Inspect exact parameters first with vividia_read(tool='tool_schema', arguments={'name': '<tool>'}) "
        "and check models_list / model_guide before starting paid cloud generations. Returned visual "
        "images (for example look=true) are already attached automatically for the next turn "
        "- do NOT call view_image on the returned file path."
    )
    parameters = {
        "tool": {
            "type": "string",
            "description": "Vividia tool name to execute (for example 'generate', 'paint_layer', 'library_import').",
        },
        "arguments": {
            "type": "object",
            "description": "Optional JSON arguments object matching the tool's schema.",
        },
        "product": {
            "type": "string",
            "enum": ["auto", "vividia", "vividia-pro"],
            "description": "Optional target app: 'auto' (default), 'vividia', or 'vividia-pro'.",
        },
    }
    required = ["tool"]
    risk = Risk.WRITE

    def run(
        self,
        ctx: AgentContext,
        tool: str,
        arguments: dict[str, Any] | None = None,
        product: str = "auto",
    ) -> str:
        if not vividia.enabled(ctx.cfg):
            return "ERROR: " + t("Vividia integration is switched off in settings.")
        clean_tool = str(tool or "").strip()
        if clean_tool in ("list_tools", "tool_schema"):
            return f"ERROR: Use vividia_read for '{clean_tool}'."
        args = arguments if isinstance(arguments, dict) else {}
        result = vividia.call_tool(
            ctx.cfg,
            clean_tool,
            args,
            product=product,
            read_only=False,
            image_dir=_image_dir(ctx),
            abort_flag=ctx.abort_flag,
        )
        if not result["ok"]:
            return f"ERROR: {result['error']}"
        output = result["text"] + _attach_images(ctx, result["images"])
        return spill_large_output(output, ctx, self.name)


def register_vividia_tools(reg: ToolRegistry) -> None:
    reg.register(VividiaReadTool())
    reg.register(VividiaActionTool())
