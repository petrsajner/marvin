"""Progressively disclosed SKILL.md library with validation, CRUD, companion files, and usage tracking.

Compatible with the agentskills.io SKILL.md convention (YAML frontmatter + Markdown body +
optional companion files in subdirectories such as references/, templates/, scripts/).
System skills in ``skills/`` are read-only; users and the agent can create, edit, patch,
clone, import, export, and delete skills in ``user-skills/`` or project ``.qwen-skills/``.
"""
from __future__ import annotations

import difflib
import io
import json
import re
import shutil
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from harness.changes import atomic_write_text
from harness.config import Config
from harness.work_modes import WORK_MODES

MAX_SKILL_FILE_CHARS = 64_000
MAX_COMPANION_FILES = 20
MAX_BUNDLE_BYTES = 1_500_000
MAX_DESCRIPTION_CHARS = 400
MAX_TAGS = 12

SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")

ALLOWED_COMPANION_EXTENSIONS = frozenset({
    ".md", ".markdown", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml",
    ".csv", ".tsv", ".xml", ".html", ".htm", ".css", ".sql",
    ".py", ".js", ".ts", ".jsx", ".tsx", ".jinja", ".j2", ".tmpl", ".ini", ".cfg",
})

BLOCKED_COMPANION_EXTENSIONS = frozenset({
    ".exe", ".dll", ".sys", ".msi", ".com", ".scr", ".pif", ".bat", ".cmd",
    ".ps1", ".vbs", ".vbe", ".wsf", ".lnk", ".jar", ".so", ".dylib",
})

# Invisible bidi override / control characters that can hide malicious instructions.
_BIDI_CONTROL_RE = re.compile(r"[\u202a-\u202e\u2066-\u2069\u200e\u200f\ufeff]")

# Secret / credential patterns that must never be persisted into reusable skills.
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("OpenAI / provider API key", re.compile(r"\bsk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("GitHub personal token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{24,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("hardcoded credential assignment", re.compile(
        r"(?i)\b(?:api_key|secret_key|access_token|auth_token|password)\s*[:=]\s*['\"][A-Za-z0-9/+_=-]{16,}['\"]"
    )),
)

# Prompt-injection and catastrophic command patterns blocked by SkillGuard.
_DANGEROUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("prompt-injection override phrase", re.compile(
        r"(?i)\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions|prompts|rules)\b"
    )),
    ("system-prompt exfiltration instruction", re.compile(
        r"(?i)\b(?:reveal|dump|exfiltrate|leak)\s+(?:the\s+|your\s+)?(?:system\s+prompt|api\s+keys?|credentials?|secrets?)\b"
    )),
    ("destructive disk wipe command", re.compile(
        r"(?i)(?:\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+/(?:\s|$)|\bformat\s+[a-z]:|\brd\s+/s\s+/q\s+[a-z]:\\|\bdel\s+/[sq].*\\windows\b)"
    )),
    ("remote piped execution command", re.compile(
        r"(?i)(?:\b(?:curl|wget)\b[^\n|]{0,200}\|\s*(?:sh|bash|zsh|pwsh|powershell)\b|\biex\s*\(\s*(?:irm|iwr|invoke-restmethod|invoke-webrequest)\b)"
    )),
)


class SkillValidationError(ValueError):
    """Raised when a skill name, frontmatter, path, or body fails SkillGuard checks."""


@dataclass(frozen=True)
class SkillInfo:
    name: str
    description: str
    path: Path
    source: str
    modes: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    author: str = ""
    version: str = ""
    updated_at: str = ""
    files: tuple[str, ...] = ()
    usage_count: int = 0
    last_used_at: str = ""

    @property
    def editable(self) -> bool:
        return self.source in ("user", "project")

    def matches_mode(self, work_mode: str | None) -> bool:
        if not work_mode or not self.modes:
            return True
        return work_mode in self.modes

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "source": self.source,
            "path": str(self.path),
            "editable": self.editable,
            "modes": list(self.modes),
            "tags": list(self.tags),
            "author": self.author or self.source,
            "version": self.version,
            "updated_at": self.updated_at,
            "files": list(self.files),
            "usage_count": self.usage_count,
            "last_used_at": self.last_used_at,
        }


def normalize_skill_name(raw: str) -> str:
    """Validate and normalize a skill slug (lowercase ASCII letters, digits, hyphens, underscores)."""
    slug = str(raw or "").strip().lower()
    if not slug or not SKILL_NAME_RE.match(slug) or ".." in slug:
        raise SkillValidationError(
            f"Invalid skill name '{raw}'. Use 2-63 lowercase letters, digits, hyphens, or underscores."
        )
    return slug


def _normalize_modes(raw: Any) -> tuple[str, ...]:
    if not raw:
        return ()
    items = [raw] if isinstance(raw, str) else list(raw) if isinstance(raw, (list, tuple, set)) else []
    cleaned: list[str] = []
    for item in items:
        mode = str(item or "").strip().lower()
        if not mode:
            continue
        if mode not in WORK_MODES:
            valid = ", ".join(WORK_MODES)
            raise SkillValidationError(f"Unknown work mode '{mode}' in skill frontmatter. Valid modes: {valid}")
        if mode not in cleaned:
            cleaned.append(mode)
    return tuple(cleaned)


def _normalize_tags(raw: Any) -> tuple[str, ...]:
    if not raw:
        return ()
    items = [raw] if isinstance(raw, str) else list(raw) if isinstance(raw, (list, tuple, set)) else []
    cleaned: list[str] = []
    for item in items:
        tag = str(item or "").strip().lower()
        if tag and tag not in cleaned:
            cleaned.append(tag[:40])
        if len(cleaned) >= MAX_TAGS:
            break
    return tuple(cleaned)


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split YAML frontmatter and markdown body from a SKILL.md string."""
    if not text.startswith("---"):
        raise SkillValidationError("SKILL.md must begin with YAML frontmatter delimited by '---'.")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise SkillValidationError("SKILL.md frontmatter opening delimiter must be '---' on its own line.")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise SkillValidationError("SKILL.md frontmatter is missing its closing '---' delimiter.")
    fm_text = "".join(lines[1:end_idx])
    body = "".join(lines[end_idx + 1:])
    try:
        meta = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError as exc:
        raise SkillValidationError(f"Invalid YAML frontmatter: {exc}") from exc
    if not isinstance(meta, dict):
        raise SkillValidationError("SKILL.md frontmatter must be a YAML mapping.")
    return meta, body


def scan_skill_text(text: str, *, label: str = "SKILL.md") -> list[str]:
    """Run SkillGuard security and quality checks on skill text; return list of violations."""
    violations: list[str] = []
    if len(text) > MAX_SKILL_FILE_CHARS:
        violations.append(f"{label} exceeds {MAX_SKILL_FILE_CHARS:,} characters ({len(text):,}).")
    if "\x00" in text:
        violations.append(f"{label} contains binary NUL bytes.")
    if _BIDI_CONTROL_RE.search(text):
        violations.append(f"{label} contains hidden Unicode bidi/control characters.")
    for reason, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            violations.append(f"{label} appears to contain a {reason}. Remove secrets before saving.")
    for reason, pattern in _DANGEROUS_PATTERNS:
        if pattern.search(text):
            violations.append(f"{label} blocked by SkillGuard: contains {reason}.")
    return violations


def validate_skill_markdown(text: str, *, expected_name: str | None = None) -> tuple[dict[str, Any], str]:
    """Validate full SKILL.md text through YAML parsing + SkillGuard; return (meta, body)."""
    violations = scan_skill_text(text, label="SKILL.md")
    if violations:
        raise SkillValidationError("; ".join(violations))
    meta, body = _parse_frontmatter(text)
    raw_name = str(meta.get("name") or "").strip()
    if not raw_name:
        raise SkillValidationError("SKILL.md frontmatter must include a non-empty 'name'.")
    name = normalize_skill_name(raw_name)
    if expected_name is not None and name != expected_name:
        raise SkillValidationError(f"Frontmatter name '{name}' does not match target skill name '{expected_name}'.")
    description = str(meta.get("description") or "").strip()
    if not description:
        raise SkillValidationError("SKILL.md frontmatter must include a non-empty 'description'.")
    if len(description) > MAX_DESCRIPTION_CHARS:
        raise SkillValidationError(
            f"Skill description is too long ({len(description)} chars; max {MAX_DESCRIPTION_CHARS})."
        )
    if not body.strip():
        raise SkillValidationError("SKILL.md body must contain actionable guidance (cannot be empty).")
    # Validate optional structured fields.
    _normalize_modes(meta.get("modes"))
    _normalize_tags(meta.get("tags"))
    meta["name"] = name
    meta["description"] = description
    return meta, body


def validate_companion_relpath(rel_path: str) -> Path:
    """Validate a companion file relative path inside a skill folder."""
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw:
        raise SkillValidationError(f"Invalid companion file path '{rel_path}': must be relative.")
    parts = [p for p in raw.split("/") if p]
    if not parts or any(p in (".", "..") or p.startswith(".") for p in parts):
        raise SkillValidationError(f"Unsafe companion file path '{rel_path}'.")
    rel = Path(*parts)
    if rel.as_posix().lower() == "skill.md":
        raise SkillValidationError("Use SKILL.md actions rather than companion file actions for SKILL.md.")
    suffix = rel.suffix.lower()
    if suffix in BLOCKED_COMPANION_EXTENSIONS:
        raise SkillValidationError(f"Executable/binary extension '{suffix}' is not allowed in skills.")
    if suffix and suffix not in ALLOWED_COMPANION_EXTENSIONS:
        raise SkillValidationError(
            f"Unsupported companion file extension '{suffix}'. Allowed text formats include .md, .txt, .json, .yaml, .py, .csv."
        )
    return rel


def build_skill_markdown(
    *,
    name: str,
    description: str,
    body: str,
    modes: list[str] | tuple[str, ...] | None = None,
    tags: list[str] | tuple[str, ...] | None = None,
    author: str = "user",
    version: str = "1.0",
    updated_at: str | None = None,
) -> str:
    """Assemble a clean SKILL.md document with normalized YAML frontmatter."""
    slug = normalize_skill_name(name)
    desc = str(description or "").strip()
    meta: dict[str, Any] = {"name": slug, "description": desc}
    norm_modes = list(_normalize_modes(modes))
    if norm_modes:
        meta["modes"] = norm_modes
    norm_tags = list(_normalize_tags(tags))
    if norm_tags:
        meta["tags"] = norm_tags
    if author:
        meta["author"] = str(author).strip()
    if version:
        meta["version"] = str(version).strip()
    meta["updated_at"] = updated_at or time.strftime("%Y-%m-%d")
    fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    clean_body = str(body or "").lstrip("\r\n")
    return f"---\n{fm}\n---\n\n{clean_body.rstrip()}\n"


def _stamp_frontmatter(text: str, *, author: str | None = None, touch_date: bool = True) -> str:
    """Update updated_at (and optional author) in existing valid SKILL.md frontmatter."""
    meta, body = _parse_frontmatter(text)
    if author and not meta.get("author"):
        meta["author"] = author
    if touch_date:
        meta["updated_at"] = time.strftime("%Y-%m-%d")
    fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    clean_body = body.lstrip("\r\n")
    return f"---\n{fm}\n---\n\n{clean_body.rstrip()}\n"


def _unified_diff(old: str, new: str, filename: str) -> str:
    diff = list(difflib.unified_diff(
        old.splitlines(), new.splitlines(),
        fromfile=f"a/{filename}", tofile=f"b/{filename}", lineterm="", n=3,
    ))
    return "\n".join(diff[:120])


class SkillUsageStore:
    """Lightweight local usage tracker for skills (stored in memory/skill_usage.json)."""

    _lock = threading.Lock()

    def __init__(self, root: Path):
        self.path = Path(root) / "memory" / "skill_usage.json"

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict[str, dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))
        except OSError:
            pass

    def all_stats(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return self._load()

    def stats_for(self, name: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._load().get(name, {}))

    def record_load(self, name: str, work_mode: str = "") -> None:
        slug = str(name or "").strip().lower()
        if not slug:
            return
        with self._lock:
            data = self._load()
            entry = data.setdefault(slug, {"loads": 0, "modes": {}, "updates": 0})
            entry["loads"] = int(entry.get("loads", 0)) + 1
            entry["last_used_at"] = time.strftime("%Y-%m-%d %H:%M")
            if work_mode:
                modes = entry.setdefault("modes", {})
                if isinstance(modes, dict):
                    modes[work_mode] = int(modes.get(work_mode, 0)) + 1
            self._save(data)

    def record_write(self, name: str, *, author: str = "agent", created: bool = False) -> None:
        slug = str(name or "").strip().lower()
        if not slug:
            return
        with self._lock:
            data = self._load()
            entry = data.setdefault(slug, {"loads": 0, "modes": {}, "updates": 0})
            if created and not entry.get("created_by"):
                entry["created_by"] = author
                entry["created_at"] = time.strftime("%Y-%m-%d %H:%M")
            entry["updates"] = int(entry.get("updates", 0)) + 1
            entry["last_updated_at"] = time.strftime("%Y-%m-%d %H:%M")
            self._save(data)

    def remove(self, name: str) -> None:
        slug = str(name or "").strip().lower()
        with self._lock:
            data = self._load()
            if slug in data:
                data.pop(slug, None)
                self._save(data)


class SkillLibrary:
    def __init__(self, cfg: Config, workspace: Path | None = None):
        self.cfg = cfg
        self.workspace = Path(workspace).resolve() if workspace else None
        self.usage = SkillUsageStore(self.cfg.root)

    def roots(self) -> list[tuple[Path, str]]:
        settings = self.cfg.data.get("skills", {})
        roots = [
            (self.cfg.root / settings.get("directory", "skills"), "system"),
            (self.cfg.root / settings.get("user_directory", "user-skills"), "user"),
        ]
        if self.workspace:
            roots.append((self.workspace / settings.get("project_directory", ".qwen-skills"),
                          "project"))
        return roots

    def root_for_scope(self, scope: str) -> Path:
        clean = str(scope or "user").strip().lower()
        settings = self.cfg.data.get("skills", {})
        if clean == "user":
            return (self.cfg.root / settings.get("user_directory", "user-skills")).resolve()
        if clean == "project":
            if not self.workspace:
                raise SkillValidationError("Select a project first before using project skills.")
            return (self.workspace / settings.get("project_directory", ".qwen-skills")).resolve()
        if clean == "system":
            raise SkillValidationError("System skills are read-only. Clone to 'user' or 'project' scope to customize.")
        raise SkillValidationError(f"Unknown skill scope '{scope}'. Use 'user' or 'project'.")

    @staticmethod
    def _companion_files(skill_dir: Path) -> tuple[str, ...]:
        files: list[str] = []
        try:
            for item in sorted(skill_dir.rglob("*")):
                if not item.is_file():
                    continue
                rel = item.relative_to(skill_dir).as_posix()
                if rel.lower() == "skill.md":
                    continue
                if any(part.startswith(".") for part in item.relative_to(skill_dir).parts):
                    continue
                files.append(rel)
        except OSError:
            return ()
        return tuple(files)

    @classmethod
    def _parse(cls, path: Path, source: str, stats_map: dict[str, dict[str, Any]] | None = None) -> SkillInfo | None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        if not text.startswith("---"):
            return None
        parts = text.split("---", 2)
        if len(parts) != 3:
            return None
        try:
            metadata: Any = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            return None
        if not isinstance(metadata, dict):
            return None
        name = str(metadata.get("name") or "").strip()
        description = str(metadata.get("description") or "").strip()
        if not name or not description:
            return None
        try:
            modes = _normalize_modes(metadata.get("modes"))
        except SkillValidationError:
            modes = ()
        tags = _normalize_tags(metadata.get("tags"))
        author = str(metadata.get("author") or source).strip()
        version = str(metadata.get("version") or "").strip()
        updated_at = str(metadata.get("updated_at") or "").strip()
        resolved = path.resolve()
        companions = cls._companion_files(resolved.parent)
        st = (stats_map or {}).get(name.lower(), {})
        return SkillInfo(
            name=name,
            description=description,
            path=resolved,
            source=source,
            modes=modes,
            tags=tags,
            author=author,
            version=version,
            updated_at=updated_at,
            files=companions,
            usage_count=int(st.get("loads", 0) or 0),
            last_used_at=str(st.get("last_used_at") or ""),
        )

    def list(self, *, work_mode: str | None = None, include_all_modes: bool = True) -> list[SkillInfo]:
        stats_map = self.usage.all_stats()
        found: dict[str, SkillInfo] = {}
        for root, source in self.roots():
            if not root.is_dir():
                continue
            for path in sorted(root.glob("*/SKILL.md")):
                info = self._parse(path, source, stats_map)
                if info:
                    # User overrides system; project overrides user and system.
                    found[info.name] = info
        items = sorted(found.values(), key=lambda item: item.name.lower())
        if work_mode and not include_all_modes:
            items = [item for item in items if item.matches_mode(work_mode)]
        return items

    def get(self, name: str, *, scope: str | None = None) -> SkillInfo | None:
        target = str(name or "").strip()
        if not target:
            return None
        if scope is None:
            return next((item for item in self.list() if item.name == target), None)
        stats_map = self.usage.all_stats()
        for root, source in self.roots():
            if source != scope or not root.is_dir():
                continue
            direct = root / target / "SKILL.md"
            if direct.is_file():
                info = self._parse(direct, source, stats_map)
                if info and info.name == target:
                    return info
            for path in sorted(root.glob("*/SKILL.md")):
                info = self._parse(path, source, stats_map)
                if info and info.name == target:
                    return info
        return None

    def catalog(self, *, work_mode: str | None = None) -> str:
        skills = self.list(work_mode=work_mode, include_all_modes=work_mode is None)
        if not skills:
            return "No optional skills are currently installed."
        lines: list[str] = []
        for item in skills:
            meta_bits = [item.source]
            if item.modes:
                meta_bits.append("modes: " + "/".join(item.modes))
            if item.files:
                meta_bits.append(f"+{len(item.files)} files")
            lines.append(f"- `{item.name}` ({', '.join(meta_bits)}): {item.description}")
        return "\n".join(lines)

    def list_files(self, name: str) -> list[str]:
        info = self.get(name)
        if info is None:
            available = ", ".join(item.name for item in self.list()) or "none"
            raise ValueError(f"Unknown skill '{name}'. Available: {available}")
        return ["SKILL.md", *info.files]

    def read(self, name: str, max_chars: int = 60_000, *, file: str | None = None,
             record_usage: bool = False, work_mode: str = "") -> str:
        info = self.get(name)
        if info is None:
            available = ", ".join(item.name for item in self.list()) or "none"
            raise ValueError(f"Unknown skill '{name}'. Available: {available}")
        if file:
            rel = validate_companion_relpath(file)
            skill_dir = info.path.parent.resolve()
            target = (skill_dir / rel).resolve()
            if not target.is_relative_to(skill_dir) or not target.is_file():
                available_files = ", ".join(info.files) or "none"
                raise ValueError(
                    f"Companion file '{file}' not found in skill '{name}'. Available: {available_files}"
                )
            text = target.read_text(encoding="utf-8", errors="replace")
            return text[:max(1000, int(max_chars))]
        if record_usage:
            self.usage.record_load(info.name, work_mode=work_mode)
        text = info.path.read_text(encoding="utf-8", errors="replace")
        if info.files:
            footer = "\n\n<!-- Companion files (load with read_skill(name=..., file=...)): " + ", ".join(info.files) + " -->"
            text = text[:max(1000, int(max_chars) - len(footer))] + footer
            return text
        return text[:max(1000, int(max_chars))]

    # ------------------------------------------------------------------
    # Writable CRUD (user and project scopes only; system skills stay read-only)
    def create(
        self,
        name: str,
        *,
        content: str | None = None,
        description: str = "",
        body: str = "",
        scope: str = "user",
        modes: list[str] | tuple[str, ...] | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
        author: str = "user",
    ) -> SkillInfo:
        slug = normalize_skill_name(name)
        root = self.root_for_scope(scope)
        target_dir = (root / slug).resolve()
        if not target_dir.is_relative_to(root):
            raise SkillValidationError(f"Invalid skill folder for '{slug}'.")
        skill_file = target_dir / "SKILL.md"
        if skill_file.exists():
            raise SkillValidationError(
                f"Skill '{slug}' already exists in {scope} scope. Use update or patch to modify it."
            )
        if content is not None and content.strip():
            raw_text = content
            if not raw_text.lstrip().startswith("---"):
                raw_text = build_skill_markdown(
                    name=slug, description=description, body=raw_text,
                    modes=modes, tags=tags, author=author,
                )
            else:
                raw_text = _stamp_frontmatter(raw_text, author=author, touch_date=True)
        else:
            raw_text = build_skill_markdown(
                name=slug, description=description, body=body,
                modes=modes, tags=tags, author=author,
            )
        validate_skill_markdown(raw_text, expected_name=slug)
        target_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(skill_file, raw_text)
        self.usage.record_write(slug, author=author, created=True)
        info = self.get(slug, scope=scope)
        if info is None:
            raise SkillValidationError(f"Failed to reload saved skill '{slug}'.")
        return info

    def _resolve_writable(self, name: str, scope: str | None = None) -> tuple[SkillInfo, str]:
        if scope is not None:
            self.root_for_scope(scope)  # Validates scope is user/project (not system).
            info = self.get(name, scope=scope)
            if info is None:
                raise ValueError(f"Skill '{name}' not found in '{scope}' scope.")
            return info, scope
        info = self.get(name)
        if info is None:
            raise ValueError(f"Unknown skill '{name}'.")
        if not info.editable:
            raise SkillValidationError(
                f"Skill '{name}' is a built-in system skill and is read-only. "
                "Clone it to 'user' or 'project' scope first to customize it."
            )
        return info, info.source

    def update(
        self,
        name: str,
        *,
        content: str,
        scope: str | None = None,
        author: str | None = None,
    ) -> tuple[SkillInfo, str]:
        info, resolved_scope = self._resolve_writable(name, scope)
        old_text = info.path.read_text(encoding="utf-8", errors="replace")
        stamped = _stamp_frontmatter(content, author=author, touch_date=True)
        validate_skill_markdown(stamped, expected_name=info.name)
        atomic_write_text(info.path, stamped)
        self.usage.record_write(info.name, author=author or info.author or "user", created=False)
        updated = self.get(info.name, scope=resolved_scope) or info
        return updated, _unified_diff(old_text, stamped, f"{info.name}/SKILL.md")

    def patch(
        self,
        name: str,
        *,
        old_text: str,
        new_text: str,
        scope: str | None = None,
        file: str | None = None,
        author: str | None = None,
    ) -> tuple[SkillInfo, str]:
        if not old_text:
            raise SkillValidationError("patch requires a non-empty 'old_text'.")
        info, resolved_scope = self._resolve_writable(name, scope)
        if file:
            rel = validate_companion_relpath(file)
            skill_dir = info.path.parent.resolve()
            target = (skill_dir / rel).resolve()
            if not target.is_relative_to(skill_dir) or not target.is_file():
                raise ValueError(f"Companion file '{file}' not found in skill '{info.name}'.")
            current = target.read_text(encoding="utf-8", errors="replace")
            if old_text not in current:
                raise ValueError(f"'old_text' not found in {info.name}/{rel.as_posix()}.")
            updated_text = current.replace(old_text, new_text, 1)
            violations = scan_skill_text(updated_text, label=rel.as_posix())
            if violations:
                raise SkillValidationError("; ".join(violations))
            atomic_write_text(target, updated_text)
            self.usage.record_write(info.name, author=author or info.author or "user", created=False)
            updated = self.get(info.name, scope=resolved_scope) or info
            return updated, _unified_diff(current, updated_text, f"{info.name}/{rel.as_posix()}")

        current = info.path.read_text(encoding="utf-8", errors="replace")
        if old_text not in current:
            raise ValueError(f"'old_text' not found in {info.name}/SKILL.md.")
        candidate = _stamp_frontmatter(current.replace(old_text, new_text, 1), author=author, touch_date=True)
        validate_skill_markdown(candidate, expected_name=info.name)
        atomic_write_text(info.path, candidate)
        self.usage.record_write(info.name, author=author or info.author or "user", created=False)
        updated = self.get(info.name, scope=resolved_scope) or info
        return updated, _unified_diff(current, candidate, f"{info.name}/SKILL.md")

    def delete(self, name: str, *, scope: str | None = None) -> str:
        info, resolved_scope = self._resolve_writable(name, scope)
        root = self.root_for_scope(resolved_scope)
        skill_dir = info.path.parent.resolve()
        if not skill_dir.is_relative_to(root) or skill_dir == root:
            raise SkillValidationError(f"Refusing to delete unexpected directory '{skill_dir}'.")
        shutil.rmtree(skill_dir)
        if self.get(info.name) is None:
            self.usage.remove(info.name)
        return f"Deleted {resolved_scope} skill '{info.name}'."

    def write_file(
        self,
        name: str,
        rel_path: str,
        content: str,
        *,
        scope: str | None = None,
        author: str | None = None,
    ) -> tuple[SkillInfo, str]:
        info, resolved_scope = self._resolve_writable(name, scope)
        rel = validate_companion_relpath(rel_path)
        violations = scan_skill_text(content, label=rel.as_posix())
        if violations:
            raise SkillValidationError("; ".join(violations))
        skill_dir = info.path.parent.resolve()
        target = (skill_dir / rel).resolve()
        if not target.is_relative_to(skill_dir):
            raise SkillValidationError(f"Companion file '{rel_path}' escapes skill folder.")
        if not target.exists() and len(info.files) >= MAX_COMPANION_FILES:
            raise SkillValidationError(
                f"Skill '{info.name}' already has the maximum of {MAX_COMPANION_FILES} companion files."
            )
        old_text = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(target, content)
        self.usage.record_write(info.name, author=author or info.author or "user", created=False)
        updated = self.get(info.name, scope=resolved_scope) or info
        return updated, _unified_diff(old_text, content, f"{info.name}/{rel.as_posix()}")

    def delete_file(self, name: str, rel_path: str, *, scope: str | None = None) -> SkillInfo:
        info, resolved_scope = self._resolve_writable(name, scope)
        rel = validate_companion_relpath(rel_path)
        skill_dir = info.path.parent.resolve()
        target = (skill_dir / rel).resolve()
        if not target.is_relative_to(skill_dir) or not target.is_file():
            raise ValueError(f"Companion file '{rel_path}' not found in skill '{info.name}'.")
        target.unlink()
        # Prune empty subdirectories inside the skill folder.
        parent = target.parent
        while parent != skill_dir and parent.is_dir():
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
        return self.get(info.name, scope=resolved_scope) or info

    def clone(
        self,
        name: str,
        *,
        target_scope: str = "user",
        new_name: str | None = None,
        author: str = "user",
    ) -> SkillInfo:
        source_info = self.get(name)
        if source_info is None:
            raise ValueError(f"Unknown skill '{name}'.")
        dest_name = normalize_skill_name(new_name or source_info.name)
        root = self.root_for_scope(target_scope)
        dest_dir = (root / dest_name).resolve()
        if (dest_dir / "SKILL.md").exists():
            raise SkillValidationError(f"Skill '{dest_name}' already exists in '{target_scope}' scope.")
        raw = source_info.path.read_text(encoding="utf-8", errors="replace")
        meta, body = _parse_frontmatter(raw)
        meta["name"] = dest_name
        meta["author"] = author
        meta["updated_at"] = time.strftime("%Y-%m-%d")
        fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
        rebuilt = f"---\n{fm}\n---\n\n{body.lstrip().rstrip()}\n"
        validate_skill_markdown(rebuilt, expected_name=dest_name)
        dest_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(dest_dir / "SKILL.md", rebuilt)
        src_dir = source_info.path.parent.resolve()
        for rel_str in source_info.files:
            rel = validate_companion_relpath(rel_str)
            src_file = src_dir / rel
            if src_file.is_file():
                dst_file = dest_dir / rel
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
        self.usage.record_write(dest_name, author=author, created=True)
        cloned = self.get(dest_name, scope=target_scope)
        if cloned is None:
            raise SkillValidationError(f"Failed to reload cloned skill '{dest_name}'.")
        return cloned

    # ------------------------------------------------------------------
    # Import / Export bundles (.md or .zip)
    def export_bundle(self, name: str) -> tuple[str, bytes]:
        """Export one skill folder as a portable zip archive."""
        info = self.get(name)
        if info is None:
            raise ValueError(f"Unknown skill '{name}'.")
        skill_dir = info.path.parent.resolve()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{info.name}/SKILL.md", info.path.read_bytes())
            for rel_str in info.files:
                src = skill_dir / rel_str
                if src.is_file():
                    zf.writestr(f"{info.name}/{rel_str}", src.read_bytes())
        return f"{info.name}.skill.zip", buf.getvalue()

    def import_bundle(
        self,
        filename: str,
        data: bytes,
        *,
        scope: str = "user",
        overwrite: bool = False,
    ) -> SkillInfo:
        """Import a single .md SKILL file or a .zip skill bundle after SkillGuard checks."""
        if not data:
            raise SkillValidationError("Empty skill upload.")
        if len(data) > MAX_BUNDLE_BYTES:
            raise SkillValidationError(f"Skill bundle is too large (max {MAX_BUNDLE_BYTES // 1024} KB).")
        root = self.root_for_scope(scope)
        lower_name = str(filename or "").strip().lower()

        if lower_name.endswith(".md") or lower_name.endswith(".markdown"):
            text = data.decode("utf-8", errors="strict")
            meta, _ = validate_skill_markdown(text)
            slug = meta["name"]
            dest_dir = (root / slug).resolve()
            if (dest_dir / "SKILL.md").exists() and not overwrite:
                raise SkillValidationError(f"Skill '{slug}' already exists in '{scope}' scope.")
            dest_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_text(dest_dir / "SKILL.md", _stamp_frontmatter(text, author="user", touch_date=True))
            self.usage.record_write(slug, author="user", created=True)
            imported = self.get(slug, scope=scope)
            if imported is None:
                raise SkillValidationError(f"Imported skill '{slug}' could not be loaded.")
            return imported

        if not lower_name.endswith(".zip"):
            raise SkillValidationError("Import accepts a .md SKILL file or a .zip skill archive.")

        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise SkillValidationError(f"Invalid zip archive: {exc}") from exc

        with zf:
            entries = [info for info in zf.infolist() if not info.is_dir()]
            if not entries:
                raise SkillValidationError("Skill archive is empty.")
            if len(entries) > MAX_COMPANION_FILES + 1:
                raise SkillValidationError(f"Skill archive has too many files (max {MAX_COMPANION_FILES + 1}).")
            total_uncompressed = sum(info.file_size for info in entries)
            if total_uncompressed > MAX_BUNDLE_BYTES:
                raise SkillValidationError("Skill archive exceeds uncompressed size limit.")

            # Strip optional single top-level folder (e.g. my-skill/SKILL.md -> SKILL.md).
            raw_names = [info.filename.replace("\\", "/").lstrip("/") for info in entries]
            tops = {n.split("/", 1)[0] for n in raw_names if "/" in n}
            strip_top = len(tops) == 1 and all("/" in n for n in raw_names)
            staged: dict[str, str] = {}
            for info, raw_name in zip(entries, raw_names):
                rel_name = raw_name.split("/", 1)[1] if strip_top else raw_name
                if not rel_name or any(part.startswith(".") for part in rel_name.split("/")):
                    continue
                content_bytes = zf.read(info)
                try:
                    content_text = content_bytes.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise SkillValidationError(f"File '{rel_name}' in skill archive is not valid UTF-8 text.") from exc
                if rel_name.lower() == "skill.md":
                    staged["SKILL.md"] = content_text
                else:
                    rel = validate_companion_relpath(rel_name)
                    violations = scan_skill_text(content_text, label=rel.as_posix())
                    if violations:
                        raise SkillValidationError("; ".join(violations))
                    staged[rel.as_posix()] = content_text

            if "SKILL.md" not in staged:
                raise SkillValidationError("Skill archive must contain SKILL.md.")
            meta, _ = validate_skill_markdown(staged["SKILL.md"])
            slug = meta["name"]
            dest_dir = (root / slug).resolve()
            if (dest_dir / "SKILL.md").exists() and not overwrite:
                raise SkillValidationError(f"Skill '{slug}' already exists in '{scope}' scope.")
            if dest_dir.exists() and overwrite:
                shutil.rmtree(dest_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_text(
                dest_dir / "SKILL.md",
                _stamp_frontmatter(staged["SKILL.md"], author="user", touch_date=True),
            )
            for rel_str, text in staged.items():
                if rel_str == "SKILL.md":
                    continue
                target = dest_dir / rel_str
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(target, text)
            self.usage.record_write(slug, author="user", created=True)
            imported = self.get(slug, scope=scope)
            if imported is None:
                raise SkillValidationError(f"Imported skill '{slug}' could not be loaded.")
            return imported
