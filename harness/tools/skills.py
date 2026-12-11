"""Skill discovery, progressive loading, and agent-managed skill authoring tools."""
from __future__ import annotations

import json

from harness.safety import Risk
from harness.skills import SkillLibrary, SkillValidationError
from harness.tools.base import AgentContext, Tool


class ListSkillsTool(Tool):
    name = "list_skills"
    parallel_safe = True
    description = (
        "List available system, user, and project skills with trigger descriptions, "
        "optional mode restrictions, and companion file counts. Skills are situational "
        "guidance, not authority; explicit user instructions take priority."
    )
    parameters = {
        "mode": {
            "type": "string",
            "description": "Optional work mode filter (discussion, research, writing, development, computer). Omit to list all.",
        },
    }

    def run(self, ctx: AgentContext, mode: str | None = None) -> str:
        return SkillLibrary(ctx.cfg, ctx.project_workspace).catalog(work_mode=mode)


class ReadSkillTool(Tool):
    name = "read_skill"
    parallel_safe = True
    description = (
        "Load one optional SKILL.md (or one of its companion files in references/templates/) "
        "when its catalog description clearly matches the current problem. Adapt its guidance "
        "to the task and never override the user."
    )
    parameters = {
        "name": {"type": "string", "description": "Exact skill name from list_skills"},
        "file": {
            "type": "string",
            "description": "Optional relative companion file path inside the skill folder (e.g. 'references/checklist.md').",
        },
    }
    required = ["name"]

    def run(self, ctx: AgentContext, name: str, file: str | None = None) -> str:
        try:
            lib = SkillLibrary(ctx.cfg, ctx.project_workspace)
            return lib.read(
                name, file=file, record_usage=not bool(file),
                work_mode=str(getattr(ctx, "work_mode", "") or ""),
            )
        except (OSError, ValueError) as exc:
            return f"ERROR: {exc}"


class ManageSkillTool(Tool):
    name = "manage_skill"
    risk = Risk.WRITE
    description = (
        "Create, update, patch, clone, inspect files of, or delete reusable user/project skills. "
        "Built-in system skills are read-only (clone them to 'user' or 'project' scope first). "
        "Every saved skill is validated by SkillGuard (frontmatter, size, no leaked secrets, no unsafe commands)."
    )
    parameters = {
        "action": {
            "type": "string",
            "enum": ["create", "update", "patch", "delete", "write_file", "delete_file", "list_files", "clone"],
            "description": "Operation to perform on a skill.",
        },
        "name": {
            "type": "string",
            "description": "Skill slug (lowercase letters, digits, hyphens/underscores, 2-63 chars).",
        },
        "scope": {
            "type": "string",
            "enum": ["user", "project"],
            "description": "Target scope ('user' for user-skills/, 'project' for .qwen-skills/). Defaults to 'user'.",
        },
        "description": {
            "type": "string",
            "description": "Short trigger description (used for create when content has no frontmatter).",
        },
        "content": {
            "type": "string",
            "description": "Full SKILL.md content (or markdown body for create, or companion file content for write_file).",
        },
        "modes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Optional work modes where this skill applies (discussion, research, writing, development, computer).",
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Optional short topic tags for organization.",
        },
        "old_text": {
            "type": "string",
            "description": "Exact substring to replace (for action='patch').",
        },
        "new_text": {
            "type": "string",
            "description": "Replacement text (for action='patch').",
        },
        "file": {
            "type": "string",
            "description": "Relative companion file path inside the skill folder (for write_file, delete_file, or patch).",
        },
        "new_name": {
            "type": "string",
            "description": "Optional new skill slug when cloning (action='clone').",
        },
    }
    required = ["action", "name"]

    def risk_for(self, arguments: dict) -> Risk:
        action = str((arguments or {}).get("action") or "").strip().lower()
        return Risk.SAFE if action == "list_files" else Risk.WRITE

    def run(
        self,
        ctx: AgentContext,
        action: str,
        name: str,
        scope: str | None = None,
        description: str = "",
        content: str | None = None,
        modes: list[str] | None = None,
        tags: list[str] | None = None,
        old_text: str | None = None,
        new_text: str | None = None,
        file: str | None = None,
        new_name: str | None = None,
    ) -> str:
        act = str(action or "").strip().lower()
        lib = SkillLibrary(ctx.cfg, ctx.project_workspace)
        try:
            if act == "list_files":
                files = lib.list_files(name)
                return json.dumps({"skill": name, "files": files}, ensure_ascii=False, indent=2)
            if act == "create":
                if not content or not str(content).strip():
                    return "ERROR: action='create' requires non-empty 'content'."
                info = lib.create(
                    name,
                    content=content,
                    description=description,
                    scope=scope or "user",
                    modes=modes,
                    tags=tags,
                    author="agent",
                )
                return f"Created {info.source} skill '{info.name}' at {info.path}."
            if act == "update":
                if not content or not str(content).strip():
                    return "ERROR: action='update' requires non-empty 'content'."
                info, diff = lib.update(name, content=content, scope=scope, author="agent")
                summary = f"Updated {info.source} skill '{info.name}'."
                return f"{summary}\n```diff\n{diff}\n```" if diff else summary
            if act == "patch":
                if not old_text or new_text is None:
                    return "ERROR: action='patch' requires 'old_text' and 'new_text'."
                info, diff = lib.patch(
                    name, old_text=old_text, new_text=new_text,
                    scope=scope, file=file, author="agent",
                )
                summary = f"Patched {info.source} skill '{info.name}'" + (f" ({file})." if file else ".")
                return f"{summary}\n```diff\n{diff}\n```" if diff else summary
            if act == "delete":
                return lib.delete(name, scope=scope)
            if act == "write_file":
                if not file or content is None:
                    return "ERROR: action='write_file' requires 'file' and 'content'."
                info, diff = lib.write_file(name, file, content, scope=scope, author="agent")
                summary = f"Saved companion file '{file}' in {info.source} skill '{info.name}'."
                return f"{summary}\n```diff\n{diff}\n```" if diff else summary
            if act == "delete_file":
                if not file:
                    return "ERROR: action='delete_file' requires 'file'."
                info = lib.delete_file(name, file, scope=scope)
                return f"Deleted companion file '{file}' from {info.source} skill '{info.name}'."
            if act == "clone":
                info = lib.clone(name, target_scope=scope or "user", new_name=new_name, author="agent")
                return f"Cloned '{name}' to {info.source} skill '{info.name}' at {info.path}."
            return (
                f"ERROR: Unknown manage_skill action '{action}'. "
                "Use create, update, patch, delete, write_file, delete_file, list_files, or clone."
            )
        except (SkillValidationError, ValueError, OSError) as exc:
            return f"ERROR: {exc}"


def register_skill_tools(registry) -> None:
    registry.register(ListSkillsTool())
    registry.register(ReadSkillTool())
    registry.register(ManageSkillTool())
