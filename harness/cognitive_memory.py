"""Built-in CPU-first associative cognitive memory (NCM) for Marvin.

Maintains a portable, single-file associative memory store
(`memory/brain.ncm.sqlite3`) that runs strictly on the CPU alongside the
existing `bge-m3` embeddings sidecar (zero GPU/VRAM usage, zero interference
with the main local model or its KV prefix cache):

  - Unified STM -> LTM episodic-semantic store with LTP deduplication.
  - Sparse CSR Hebbian + temporal + continuation + anchor + semantic graph
    (zero N x N dense matrices; scales smoothly past 10,000+ episodes).
  - Bi-temporal conflict resolution (`SUPERSEDES` directed chains with lateral
    inhibition redirecting activation from obsolete claims to current truth).
  - Ebbinghaus / ACT-R retention decay that archives old trivial STM chatter
    while preserving substantive episodes, LTM lessons, and pinned rules.
  - O(E) sparse community detection ("Digital Sleep") synthesizing 2nd-order
    cross-session pattern hubs and inter-hub cortical links.
  - Adaptive Resonance Gate that suppresses injection (0 tokens, 0 KV delta)
    on unrelated queries.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np

from harness.config import Config
from harness.internal_messages import INTERNAL_USER_PREFIXES
from harness.next_step import split_next_step

SCHEMA_VERSION = "marvin-ncm-v2"
SECONDS_PER_DAY = 86400.0
DEFAULT_DIM = 1024

# All pattern matching runs on ASCII accent-folded lowercase text so both
# accented Czech, unaccented Czech, and English match uniformly without placing
# non-ASCII locale literals in Python source files.
_STOPWORDS = frozenset({
    "a", "aby", "ale", "ani", "ano", "asi", "bez", "bude", "budou", "byl", "byla",
    "byli", "bylo", "byt", "co", "coz", "dalsi", "do", "ho", "i", "jak", "jako",
    "je", "jeho", "jeji", "jejich", "jen", "jeste", "ji", "jine", "jiz", "jsme",
    "jsou", "jsem", "k", "kam", "kde", "kdo", "kdy", "kdyz", "ke", "ktere",
    "kterou", "ktery", "ma", "maji", "mam", "mame", "me", "mezi", "mi", "mit",
    "mne", "mnou", "muj", "muze", "muzeme", "muzes", "na", "nad", "nam", "nas",
    "ne", "nebo", "nejsou", "neni", "nez", "nic", "o", "od", "pak", "po", "pod",
    "podle", "pokud", "pouze", "pro", "proto", "protoze", "pred", "pres", "pri",
    "se", "si", "sice", "svuj", "ta", "tak", "take", "taky", "tam", "ted", "ten",
    "tento", "ti", "tim", "to", "toho", "tohle", "tom", "tomu", "tu", "tuto",
    "tvuj", "ty", "u", "uz", "v", "vam", "vas", "ve", "vice", "vse", "vsechny",
    "vsak", "z", "za", "zda", "zde", "ze", "zpet",
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "just", "into", "about",
    "your", "user", "marvin", "saved", "errors", "pokracuj", "chci", "prosim",
    "prosimte", "udelej", "pojd", "pojdme", "jaky", "jaka", "jake", "kolik",
    "muzete", "muzu", "potrebuji", "potrebuju", "uzivatel", "uzivatele", "uzivateli",
    "vysvetli", "napis", "strucne", "rozdil", "vymysli", "preloz", "proc",
    "mode", "computer", "research", "development", "discussion", "writing",
    "soubor", "projekt", "projektu", "test", "testy", "hra", "hru", "hry",
})

_ASCII_TOKEN_RE = re.compile(r"[a-z0-9_.-]{2,}")
_DATE_RE = re.compile(r"(202\d-\d{2}(?:-\d{2})?)")
_CONTINUATION_RE = re.compile(r"Continuation from chat ([a-zA-Z0-9_-]+)")
_ERROR_RE = re.compile(r"(?:Traceback|Error:|Exception:|ERROR:|failed|selhal[^\n]{0,80})", re.IGNORECASE)
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s\"'`<>|]+|[a-zA-Z0-9_.-]+/[a-zA-Z0-9_./-]+\.[a-zA-Z0-9]{1,6})")

# Domain-agnostic valence & temporal-revision cues evaluated on accent-folded text.
_PRAISE_FOLDED_RE = re.compile(
    r"\b(super|skvel|vyborn|povedla|parad|diky|perfektn|funguje skvele|takhle jo|spravne|great job|works great|awesome)\b"
)
_CORRECTION_FOLDED_RE = re.compile(
    r"\b(spatne|nefunguje|chyba|error|nikdy|nesmi|zrus|oprava|fix|ted funguje|uz neni nutne|platil jen pro|regrese|never|always|fixed)\b"
)
_EXPLICIT_SUPERSEDE_FOLDED_RE = re.compile(
    r"(?:drivejsi zaznam|platil jen|plati do|uz neni nutne|uz neplati|"
    r"druhy test|ted dochazeji|ted dorazi|ted funguje|"
    r"\bno longer\b|\bnow works\b|\bsupersedes\b|\breplaced by\b|\bfixed in\b)"
)
_NEGATIVE_CAP_FOLDED_RE = re.compile(
    r"(?:nedostanou|nedorazi|nefunguje|nelze|vzdy jako prvni krok|"
    r"ponechat uzivateli|does not reach|cannot|unavailable|fails to)"
)
_POSITIVE_CAP_FOLDED_RE = re.compile(
    r"(?:dochazeji|dorazi|funguje|uz neni nutne|na pozadi|now works|works in background|verified)"
)
_PINNED_RULE_FOLDED_RE = re.compile(r"\b(?:nikdy|vzdy|never|always|pravidl|rule)\b")


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def fold_text(text: str) -> str:
    return strip_accents((text or "").lower())


def estimate_tokens(text: str) -> int:
    """Rough mixed Czech/English token estimate matching Marvin's calibrated ratio."""
    if not text:
        return 0
    return max(1, int(round(len(text) / 3.6)))


def extract_anchors(text: str) -> set[str]:
    """Extract normalized symbolic anchors (diacritics-folded + light morphological stems)."""
    folded = fold_text(text)
    out: set[str] = set()
    for raw in _ASCII_TOKEN_RE.findall(folded):
        tok = raw.strip("._-")
        if len(tok) < 3 or tok in _STOPWORDS:
            continue
        if tok.isdigit() and len(tok) < 3:
            continue
        out.add(tok)
        if len(tok) >= 7 and tok.isalpha():
            out.add(tok[:6])
        if any(sep in tok for sep in (".", "_", "-")):
            for part in re.split(r"[._-]+", tok):
                if len(part) >= 3 and part not in _STOPWORDS:
                    out.add(part)
    return out


def _parse_date_hint(date_hint: str) -> float | None:
    if not date_hint:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            return datetime.strptime(date_hint, fmt).timestamp()
        except ValueError:
            continue
    return None


def _flatten_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    return ""


def _is_real_user_message(msg: dict) -> bool:
    if msg.get("role") != "user":
        return False
    txt = _flatten_content(msg.get("content")).strip()
    return bool(txt) and not txt.startswith(INTERNAL_USER_PREFIXES)


def _norm_fact_key(text: str) -> str:
    return " ".join(fold_text(text).split())[:120]


@dataclass
class Episode:
    """One real user-to-assistant conversational turn."""
    episode_id: str
    session_id: str
    turn_index: int
    timestamp: float
    work_mode: str
    workspace: str
    session_title: str
    user_text: str
    assistant_text: str
    tools_used: list[str] = field(default_factory=list)
    errors_seen: list[str] = field(default_factory=list)
    files_touched: list[str] = field(default_factory=list)
    memory_saves: list[str] = field(default_factory=list)
    continues_session: str = ""
    valence_hint: float = 0.25

    def compact_text(self, max_chars: int = 1050) -> str:
        parts = [f"USER: {self.user_text[:450].strip()}"]
        if self.assistant_text:
            parts.append(f"MARVIN: {self.assistant_text[:560].strip()}")
        if self.memory_saves:
            parts.append("SAVED: " + " | ".join(self.memory_saves)[:240])
        if self.errors_seen:
            parts.append("ERRORS: " + " | ".join(self.errors_seen[:3])[:180])
        return "\n".join(parts)[:max_chars]


@dataclass
class MarkdownFact:
    fact_id: str
    scope: str
    line_no: int
    text: str
    date_hint: str = ""


@dataclass
class RecalledMemory:
    item_id: str
    text: str
    score: float
    tier: str                      # stm | ltm | second_order
    source_sessions: list[str] = field(default_factory=list)
    timestamp: float = 0.0
    why: str = ""


@dataclass
class RecallResult:
    items: list[RecalledMemory] = field(default_factory=list)
    latency_ms: float = 0.0
    injected_tokens: int = 0
    debug: dict = field(default_factory=dict)

    @property
    def combined_text(self) -> str:
        return "\n\n".join(it.text for it in self.items)


@dataclass
class BrainNode:
    node_id: str
    text: str
    tier: str                      # stm | ltm | second_order
    created_ts: float
    last_accessed_ts: float
    seq_order: int
    session_id: str = ""
    work_mode: str = "discussion"
    workspace: str = ""
    valence: float = 0.5
    reinforcements: int = 1
    access_count: int = 0
    pinned: bool = False
    archived: bool = False
    anchors: set[str] = field(default_factory=set)
    source_sessions: list[str] = field(default_factory=list)
    member_ids: list[str] = field(default_factory=list)
    superseded_by: str | None = None
    continues_session: str = ""
    parent_episode_id: str = ""
    community_id: int = -1

    @property
    def is_fact(self) -> bool:
        return (":fact" in self.node_id) or self.node_id.startswith("mem:")

    def half_life_days(self) -> float:
        if self.pinned or self.tier == "second_order":
            return 3650.0
        base = 90.0 if self.tier == "stm" else 365.0
        if self.is_fact:
            base = max(base, 540.0)
        valence_mult = 0.5 + 2.5 * (self.valence ** 2)
        ltp_mult = 1.0 + 0.55 * math.log1p(max(0, self.reinforcements - 1) + self.access_count)
        return base * valence_mult * ltp_mult

    def retention(self, now_ts: float) -> float:
        if self.pinned or self.tier == "second_order":
            return 1.0
        ref_ts = max(self.created_ts, self.last_accessed_ts)
        age_days = max(0.0, (now_ts - ref_ts) / SECONDS_PER_DAY)
        return math.exp(-math.log(2.0) * age_days / max(self.half_life_days(), 1.0))


def extract_episodes_from_messages(
    session_id: str,
    meta: dict,
    messages: list[dict],
) -> list[Episode]:
    """Segment a Marvin session's raw messages into clean chronological episodes."""
    work_mode = str(meta.get("work_mode") or meta.get("mode") or "discussion")
    ws = str(meta.get("workspace") or "")
    ws_name = Path(ws).name if ws else ""
    title = str(meta.get("title") or "")
    base_ts = float(meta.get("created") or meta.get("updated") or time.time())
    end_ts = float(meta.get("updated") or base_ts)

    turns: list[list[dict]] = []
    current: list[dict] = []
    for msg in messages:
        if _is_real_user_message(msg):
            if current:
                turns.append(current)
            current = [msg]
        elif current:
            current.append(msg)
    if current:
        turns.append(current)

    episodes: list[Episode] = []
    n_turns = max(1, len(turns))
    for t_idx, group in enumerate(turns):
        u_text = _flatten_content(group[0].get("content")).strip()
        ts = float(group[0].get("ts") or group[0].get("timestamp") or 0.0)
        if ts <= 0:
            frac = t_idx / max(1, n_turns - 1) if n_turns > 1 else 0.0
            ts = base_ts + frac * max(0.0, end_ts - base_ts)

        asst_parts: list[str] = []
        tools_used: list[str] = []
        errors_seen: list[str] = []
        files_touched: list[str] = []
        memory_saves: list[str] = []

        for m in group[1:]:
            role = m.get("role")
            txt = _flatten_content(m.get("content"))
            if role == "assistant":
                cleaned, _ = split_next_step(txt)
                cleaned = cleaned.strip()
                if cleaned:
                    asst_parts.append(cleaned)
                for tc in m.get("tool_calls") or []:
                    fn = (tc.get("function") or {}).get("name", "")
                    args_raw = (tc.get("function") or {}).get("arguments", "")
                    if fn and fn not in tools_used:
                        tools_used.append(fn)
                    if fn in ("save_memory", "memory"):
                        try:
                            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                            if isinstance(args, dict) and args.get("fact"):
                                act = str(args.get("action") or "save").lower()
                                if act in ("save", "replace"):
                                    memory_saves.append(str(args["fact"]).strip())
                        except ValueError:
                            pass
                    if isinstance(args_raw, str):
                        for p in _PATH_RE.findall(args_raw)[:3]:
                            if p not in files_touched:
                                files_touched.append(p)
            elif role == "tool":
                for err in _ERROR_RE.findall(txt[:1200])[:2]:
                    e_clean = " ".join(err.split())[:140]
                    if e_clean and e_clean not in errors_seen:
                        errors_seen.append(e_clean)

        substantive = [p for p in asst_parts if len(p) >= 25]
        if not substantive:
            asst_summary = " ".join(asst_parts)[:700]
        elif len(substantive) == 1:
            asst_summary = substantive[0][:1200]
        else:
            asst_summary = (substantive[-1][:950] + "\n" + substantive[0][:250]).strip()

        if u_text.strip().lower() == "/handoff" and len(asst_summary) < 80:
            continue
        if len(u_text.strip()) <= 12 and len(asst_summary.strip()) < 60 and not memory_saves:
            continue

        cont_match = _CONTINUATION_RE.search(u_text[:200])
        continues = cont_match.group(1) if cont_match else ""

        folded_u = fold_text(u_text)
        folded_all = fold_text(f"{u_text}\n{asst_summary}")
        valence = 0.2
        if memory_saves:
            valence += 0.45
        if _PRAISE_FOLDED_RE.search(folded_u):
            valence += 0.35
        if _CORRECTION_FOLDED_RE.search(folded_all):
            valence += 0.30
        if errors_seen and substantive:
            valence += 0.20
        if len(u_text) > 120:
            valence += 0.10
        valence = min(1.0, valence)

        episodes.append(Episode(
            episode_id=f"{session_id}#t{t_idx:03d}",
            session_id=session_id,
            turn_index=t_idx,
            timestamp=ts,
            work_mode=work_mode,
            workspace=ws_name,
            session_title=title,
            user_text=u_text[:1500],
            assistant_text=asst_summary[:1500],
            tools_used=tools_used[:12],
            errors_seen=errors_seen[:5],
            files_touched=files_touched[:8],
            memory_saves=memory_saves,
            continues_session=continues,
            valence_hint=valence,
        ))
    return episodes


def collect_markdown_facts(cfg: Config, workspace: Path | None = None) -> list[MarkdownFact]:
    """Read durable markdown bullets from global, mode, and optional project memory files."""
    settings = cfg.data.get("memory", {})
    base_dir = cfg.root / settings.get("directory", settings.get("global_dir", "memory"))
    sources: list[tuple[str, Path]] = []
    if base_dir.is_dir():
        for path in sorted(base_dir.rglob("*.md")):
            if path.name == settings.get("global_filename", "GLOBAL.md"):
                scope = "global"
            elif path.name == settings.get("development_filename", "MEMORY.md"):
                scope = "mode:development"
            else:
                scope = f"mode:{path.stem}"
            sources.append((scope, path))
    if workspace:
        proj_path = Path(workspace) / settings.get("project_filename", "QWEN_MEMORY.md")
        if proj_path.is_file():
            sources.append((f"project:{Path(workspace).name}", proj_path))

    facts: list[MarkdownFact] = []
    for scope, path in sources:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line_no, raw in enumerate(lines, 1):
            stripped = raw.strip()
            if not stripped.startswith("- "):
                continue
            body = stripped[2:].strip()
            if not body:
                continue
            m = _DATE_RE.search(body)
            facts.append(MarkdownFact(
                fact_id=f"mem:{scope}:{line_no}",
                scope=scope,
                line_no=line_no,
                text=body,
                date_hint=m.group(1) if m else "",
            ))
    return facts


class CognitiveBrain:
    """Scalable, incremental, single-file CPU associative memory engine."""

    def __init__(
        self,
        *,
        dim: int = DEFAULT_DIM,
        min_cos_gate: float = 0.49,
        min_z_gate: float = 2.0,
        spread_alpha: float = 0.34,
        max_community_size: int = 18,
        archive_retention_threshold: float = 0.12,
        enable_second_order: bool = True,
        enable_superseding: bool = True,
        enable_spreading: bool = True,
    ) -> None:
        self.dim = dim
        self.min_cos_gate = min_cos_gate
        self.min_z_gate = min_z_gate
        self.spread_alpha = spread_alpha
        self.max_community_size = max_community_size
        self.archive_retention_threshold = archive_retention_threshold
        self.enable_second_order = enable_second_order
        self.enable_superseding = enable_superseding
        self.enable_spreading = enable_spreading

        # Invariant: nodes[0 : _n_base] are base STM/LTM nodes;
        #            nodes[_n_base : len(nodes)] are 2nd-order pattern hubs.
        self.nodes: list[BrainNode] = []
        self._n_base: int = 0
        self.id_to_idx: dict[str, int] = {}
        self._vec_cap: int = 256
        self._vec_buf: np.ndarray = np.zeros((self._vec_cap, self.dim), dtype=np.float16)
        self._n_vecs: int = 0

        self.adj: list[dict[int, float]] = []
        self._csr_dirty: bool = True
        self._csr_indptr: np.ndarray = np.zeros(1, dtype=np.int32)
        self._csr_indices: np.ndarray = np.zeros(0, dtype=np.int32)
        self._csr_weights: np.ndarray = np.zeros(0, dtype=np.float32)

        self.anchor_postings: dict[str, set[int]] = defaultdict(set)
        self.session_nodes: dict[str, list[int]] = defaultdict(list)
        self.workspace_hi_nodes: dict[str, list[int]] = defaultdict(list)
        self._fact_norm_index: dict[str, int] = {}

        self.direct_supersedes: dict[int, int] = {}
        self.supersedes_map: dict[int, int] = {}
        self.rejected_supersedes: set[tuple[str, str]] = set()
        self.indexed_sessions: dict[str, float] = {}  # session_id -> messages.jsonl mtime

        self._turns_since_sleep: int = 0
        self._sleep_cycles: int = 0

    # -- vector helpers -----------------------------------------------------
    def _append_vec(self, vec: np.ndarray) -> int:
        v = np.asarray(vec, dtype=np.float32)
        if v.shape[0] != self.dim and self._n_vecs == 0:
            self.dim = int(v.shape[0])
            self._vec_buf = np.zeros((self._vec_cap, self.dim), dtype=np.float16)
        norm = float(np.linalg.norm(v))
        if norm > 1e-12:
            v = v / norm
        if self._n_vecs >= self._vec_cap:
            new_cap = max(self._vec_cap * 2, self._n_vecs + 256)
            new_buf = np.zeros((new_cap, self.dim), dtype=np.float16)
            new_buf[: self._n_vecs] = self._vec_buf[: self._n_vecs]
            self._vec_buf = new_buf
            self._vec_cap = new_cap
        idx = self._n_vecs
        self._vec_buf[idx] = v.astype(np.float16)
        self._n_vecs += 1
        return idx

    def _dot_all(self, q_vec: np.ndarray, *, end: int | None = None) -> np.ndarray:
        n = self._n_vecs if end is None else min(end, self._n_vecs)
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        q = np.asarray(q_vec, dtype=np.float32)
        if n <= 4096:
            return (self._vec_buf[:n].astype(np.float32) @ q).astype(np.float32)
        out = np.empty(n, dtype=np.float32)
        for s in range(0, n, 4096):
            e = min(n, s + 4096)
            out[s:e] = self._vec_buf[s:e].astype(np.float32) @ q
        return out

    def _idf(self, tok: str) -> float:
        df = len(self.anchor_postings.get(tok, ()))
        if df == 0:
            return 2.0
        return math.log((max(1, len(self.nodes)) + 1.0) / (df + 1.0)) + 1.0

    # -- sparse graph / CSR -------------------------------------------------
    def _add_edge(self, u: int, v: int, w: float) -> None:
        if u == v or w <= 0.0:
            return
        if w > self.adj[u].get(v, 0.0):
            self.adj[u][v] = float(w)
            self.adj[v][u] = float(w)
            self._csr_dirty = True

    def _clear_node_edges(self, idx: int) -> None:
        for nb in list(self.adj[idx].keys()):
            self.adj[nb].pop(idx, None)
        self.adj[idx].clear()
        self._csr_dirty = True

    def _rebuild_csr(self) -> None:
        n = len(self.nodes)
        if n == 0:
            self._csr_indptr = np.zeros(1, dtype=np.int32)
            self._csr_indices = np.zeros(0, dtype=np.int32)
            self._csr_weights = np.zeros(0, dtype=np.float32)
            self._csr_dirty = False
            return
        deg = np.array([float(sum(d.values())) if d else 0.0 for d in self.adj], dtype=np.float32)
        total_nnz = sum(len(d) for d in self.adj)
        indptr = np.zeros(n + 1, dtype=np.int32)
        indices = np.empty(total_nnz, dtype=np.int32)
        weights = np.empty(total_nnz, dtype=np.float32)
        pos = 0
        for v in range(n):
            indptr[v] = pos
            for u, w in self.adj[v].items():
                du = deg[u]
                if du > 1e-9:
                    indices[pos] = u
                    weights[pos] = w / du
                    pos += 1
        indptr[n] = pos
        self._csr_indptr = indptr
        self._csr_indices = indices[:pos]
        self._csr_weights = weights[:pos]
        self._csr_dirty = False

    def _csr_propagate(self, vec: np.ndarray) -> np.ndarray:
        if self._csr_dirty:
            self._rebuild_csr()
        n = len(self.nodes)
        if n == 0 or self._csr_indices.size == 0:
            return np.zeros(n, dtype=np.float32)
        products = self._csr_weights * vec[self._csr_indices]
        counts = np.diff(self._csr_indptr)
        rows = np.repeat(np.arange(n, dtype=np.int32), counts)
        return np.bincount(rows, weights=products, minlength=n).astype(np.float32)

    # -- temporal superseding -----------------------------------------------
    def _resolve_supersede_chains(self) -> None:
        self.supersedes_map = {}
        for nd in self.nodes:
            nd.superseded_by = None
        for old_i, new_j in list(self.direct_supersedes.items()):
            if old_i >= self._n_base or new_j >= self._n_base:
                self.direct_supersedes.pop(old_i, None)
                continue
            cur = new_j
            visited = {old_i}
            while cur in self.direct_supersedes and cur not in visited:
                visited.add(cur)
                cur = self.direct_supersedes[cur]
            if cur < self._n_base:
                self.supersedes_map[old_i] = cur
                self.nodes[old_i].superseded_by = self.nodes[cur].node_id
                self._clear_node_edges(old_i)

    def _check_incremental_supersede(self, new_idx: int, sims: np.ndarray) -> None:
        if not self.enable_superseding or new_idx == 0:
            return
        b = self.nodes[new_idx]
        if b.tier == "second_order":
            return
        b_folded = fold_text(b.text)
        if not (_EXPLICIT_SUPERSEDE_FOLDED_RE.search(b_folded) and _POSITIVE_CAP_FOLDED_RE.search(b_folded)):
            return

        k = min(25, new_idx)
        cand_idxs = np.argpartition(-sims[:new_idx], k - 1)[:k] if new_idx > k else np.arange(new_idx)
        changed = False
        for raw_i in cand_idxs:
            i = int(raw_i)
            cos = float(sims[i])
            if cos < 0.65:
                continue
            a = self.nodes[i]
            if a.tier == "second_order" or a.archived or a.created_ts > b.created_ts:
                continue
            if (a.node_id, b.node_id) in self.rejected_supersedes:
                continue
            if a.is_fact and not b.is_fact:
                continue
            if not _NEGATIVE_CAP_FOLDED_RE.search(fold_text(a.text)):
                continue
            shared = a.anchors & b.anchors
            jacc = len(shared) / max(1, len(a.anchors | b.anchors))
            if jacc < 0.14 and cos < 0.78:
                continue
            prev = self.direct_supersedes.get(i)
            if prev is None or self.nodes[prev].created_ts <= b.created_ts:
                self.direct_supersedes[i] = new_idx
                changed = True
                if ":fact" in a.node_id and a.parent_episode_id in self.id_to_idx:
                    p_idx = self.id_to_idx[a.parent_episode_id]
                    if p_idx != new_idx and p_idx < self._n_base and p_idx not in self.direct_supersedes:
                        p_sim = float(np.dot(
                            self._vec_buf[p_idx].astype(np.float32),
                            self._vec_buf[i].astype(np.float32),
                        ))
                        if p_sim >= 0.68:
                            self.direct_supersedes[p_idx] = new_idx
        if changed:
            self._resolve_supersede_chains()

    def apply_supersede(self, old_id: str, new_id: str) -> bool:
        if old_id not in self.id_to_idx or new_id not in self.id_to_idx or old_id == new_id:
            return False
        oi, ni = self.id_to_idx[old_id], self.id_to_idx[new_id]
        if oi >= self._n_base or ni >= self._n_base:
            return False
        self.rejected_supersedes.discard((old_id, new_id))
        self.direct_supersedes[oi] = ni
        self._resolve_supersede_chains()
        return True

    def reject_supersede(self, old_id: str, new_id: str) -> bool:
        self.rejected_supersedes.add((old_id, new_id))
        changed = False
        if old_id in self.id_to_idx:
            oi = self.id_to_idx[old_id]
            target = self.id_to_idx.get(new_id)
            if target is not None and self.direct_supersedes.get(oi) == target:
                del self.direct_supersedes[oi]
                changed = True
            elif not new_id and oi in self.direct_supersedes:
                del self.direct_supersedes[oi]
                changed = True
        if changed:
            self._resolve_supersede_chains()
        return changed

    def superseded_fact_texts(self) -> set[str]:
        """Normalized prefixes of declarative facts superseded by newer verified truth."""
        out: set[str] = set()
        for old_i in self.supersedes_map:
            nd = self.nodes[old_i]
            if nd.is_fact:
                out.add(_norm_fact_key(nd.text)[:72])
        return out

    def ambiguous_conflict_candidates(self, limit: int = 10) -> list[dict]:
        base_idxs = [
            i for i in range(self._n_base)
            if not self.nodes[i].archived and i not in self.supersedes_map and self.nodes[i].is_fact
        ]
        if len(base_idxs) < 2:
            return []
        sub = self._vec_buf[base_idxs].astype(np.float32)
        sim = sub @ sub.T
        cands: list[dict] = []
        for a_pos in range(len(base_idxs)):
            for b_pos in range(a_pos + 1, len(base_idxs)):
                c = float(sim[a_pos, b_pos])
                if 0.62 <= c < 0.90:
                    na, nb = self.nodes[base_idxs[a_pos]], self.nodes[base_idxs[b_pos]]
                    if na.created_ts > nb.created_ts:
                        na, nb = nb, na
                    if (na.node_id, nb.node_id) in self.rejected_supersedes:
                        continue
                    cands.append({
                        "cos": round(c, 3),
                        "older_id": na.node_id,
                        "older_text": na.text[:220],
                        "newer_id": nb.node_id,
                        "newer_text": nb.text[:220],
                    })
        cands.sort(key=lambda x: -x["cos"])
        return cands[:limit]

    # -- incremental insertion & sparse wiring ------------------------------
    def _allocate_base_slot(self, node: BrainNode, vec: np.ndarray) -> int:
        v = np.asarray(vec, dtype=np.float32)
        if v.shape[0] != self.dim and self._n_vecs == 0:
            self.dim = int(v.shape[0])
            self._vec_buf = np.zeros((self._vec_cap, self.dim), dtype=np.float16)
        norm = float(np.linalg.norm(v))
        if norm > 1e-12:
            v = v / norm
        v16 = v.astype(np.float16)

        if self._n_base == len(self.nodes):
            idx = self._append_vec(v)
            node.seq_order = idx
            self.nodes.append(node)
            self.adj.append({})
            self.id_to_idx[node.node_id] = idx
            self._n_base += 1
            return idx

        # Relocate the first hub to the tail so base node indices never shift.
        old_h = self._n_base
        hub = self.nodes[old_h]
        new_h = self._append_vec(self._vec_buf[old_h].astype(np.float32))
        hub.seq_order = new_h
        self.nodes.append(hub)
        self.adj.append({})
        self.id_to_idx[hub.node_id] = new_h
        for nb, w in list(self.adj[old_h].items()):
            self.adj[nb].pop(old_h, None)
            self.adj[nb][new_h] = w
            self.adj[new_h][nb] = w
        self.adj[old_h].clear()
        for tok in hub.anchors:
            postings = self.anchor_postings.get(tok)
            if postings is not None:
                postings.discard(old_h)
                postings.add(new_h)

        idx = old_h
        node.seq_order = idx
        self.nodes[idx] = node
        self._vec_buf[idx] = v16
        self.id_to_idx[node.node_id] = idx
        self._n_base += 1
        self._csr_dirty = True
        return idx

    def _wire_incremental_edges(self, idx: int, sims: np.ndarray) -> None:
        node = self.nodes[idx]
        prev_n = sims.shape[0]
        if prev_n == 0:
            return

        if node.session_id and self.session_nodes[node.session_id]:
            prev_i = self.session_nodes[node.session_id][-1]
            if prev_i not in self.supersedes_map and not self.nodes[prev_i].archived:
                if self.nodes[prev_i].parent_episode_id == node.parent_episode_id:
                    self._add_edge(idx, prev_i, 0.80)
                elif float(sims[prev_i]) >= 0.52:
                    self._add_edge(idx, prev_i, 0.35)

        if node.continues_session:
            for sid, prev_idxs in self.session_nodes.items():
                if sid.startswith(node.continues_session) or node.continues_session.startswith(sid):
                    active_prev = [k for k in prev_idxs if k not in self.supersedes_map and not self.nodes[k].archived]
                    if not active_prev:
                        continue
                    targets = sorted(
                        active_prev,
                        key=lambda k: (self.nodes[k].valence, self.nodes[k].created_ts),
                        reverse=True,
                    )[:3]
                    if active_prev[-1] not in targets:
                        targets.append(active_prev[-1])
                    for t in targets:
                        self._add_edge(idx, t, 0.85)

        if node.workspace and node.valence >= 0.65:
            peers = [
                k for k in self.workspace_hi_nodes[node.workspace]
                if k not in self.supersedes_map and not self.nodes[k].archived
            ]
            if peers:
                scored = sorted(
                    peers,
                    key=lambda k: (1 if self.nodes[k].session_id != node.session_id else 0, float(sims[k])),
                    reverse=True,
                )[:8]
                for k in scored:
                    if self.nodes[k].session_id != node.session_id:
                        self._add_edge(idx, k, 0.62)
                    elif float(sims[k]) >= 0.55:
                        self._add_edge(idx, k, 0.40)

        cand_anchor_score: Counter[int] = Counter()
        for tok in node.anchors:
            postings = self.anchor_postings.get(tok)
            if not postings or len(postings) > 24:
                continue
            idf_w = self._idf(tok)
            if idf_w < 2.8:
                continue
            for peer in postings:
                if peer < prev_n and peer not in self.supersedes_map and not self.nodes[peer].archived:
                    cand_anchor_score[peer] += idf_w
        for peer, score in cand_anchor_score.most_common(6):
            if score >= 8.5 and float(sims[peer]) >= 0.52:
                self._add_edge(idx, peer, min(0.75, 0.07 * score))

        k_sem = min(6, prev_n)
        top_cands = np.argpartition(-sims, k_sem - 1)[:k_sem] if prev_n > k_sem else np.arange(prev_n)
        wired = 0
        for j in sorted((int(x) for x in top_cands), key=lambda x: -float(sims[x])):
            c = float(sims[j])
            if c < 0.68:
                break
            if j in self.supersedes_map or self.nodes[j].archived:
                continue
            w = min(0.88, (c ** 2) * (1.10 if self.nodes[j].session_id != node.session_id else 0.90))
            self._add_edge(idx, j, w)
            wired += 1
            if wired >= 4:
                break

    def _insert_node(self, node: BrainNode, vec: np.ndarray) -> int:
        if node.node_id in self.id_to_idx:
            ex_i = self.id_to_idx[node.node_id]
            ex = self.nodes[ex_i]
            ex.last_accessed_ts = max(ex.last_accessed_ts, node.created_ts)
            return ex_i

        if node.is_fact:
            norm = _norm_fact_key(node.text)
            if norm in self._fact_norm_index:
                ex_i = self._fact_norm_index[norm]
                ex = self.nodes[ex_i]
                ex.reinforcements += 1
                ex.last_accessed_ts = max(ex.last_accessed_ts, node.created_ts)
                return ex_i
            for k_norm, ex_i in self._fact_norm_index.items():
                if norm[:65] == k_norm[:65]:
                    ex = self.nodes[ex_i]
                    ex.reinforcements += 1
                    ex.last_accessed_ts = max(ex.last_accessed_ts, node.created_ts)
                    return ex_i

        prev_n = self._n_base
        sims = self._dot_all(vec, end=prev_n) if prev_n > 0 else np.zeros(0, dtype=np.float32)
        idx = self._allocate_base_slot(node, vec)

        if node.is_fact:
            self._fact_norm_index[_norm_fact_key(node.text)] = idx
        for tok in node.anchors:
            self.anchor_postings[tok].add(idx)

        if prev_n > 0:
            self._check_incremental_supersede(idx, sims)
        if idx not in self.supersedes_map:
            self._wire_incremental_edges(idx, sims)

        if node.session_id:
            self.session_nodes[node.session_id].append(idx)
        if node.workspace and node.valence >= 0.65:
            self.workspace_hi_nodes[node.workspace].append(idx)
        return idx

    def ingest_turn(
        self,
        episode: Episode,
        *,
        ep_vec: np.ndarray,
        fact_vecs: list[np.ndarray] | None = None,
        auto_sleep_every: int = 40,
        embed_fn: Callable[[list[str]], np.ndarray] | None = None,
    ) -> list[int]:
        inserted: list[int] = []
        text = episode.compact_text(max_chars=1050)
        ep_node = BrainNode(
            node_id=episode.episode_id,
            text=text,
            tier="stm" if episode.valence_hint < 0.55 else "ltm",
            created_ts=episode.timestamp,
            last_accessed_ts=episode.timestamp,
            seq_order=self._n_base,
            session_id=episode.session_id,
            work_mode=episode.work_mode,
            workspace=episode.workspace,
            valence=episode.valence_hint,
            anchors=extract_anchors(f"{text} {episode.workspace} {episode.session_title}"),
            source_sessions=[episode.session_id] if episode.session_id else [],
            continues_session=episode.continues_session,
            parent_episode_id=episode.episode_id,
        )
        inserted.append(self._insert_node(ep_node, ep_vec))

        for k, mem_text in enumerate(episode.memory_saves):
            if fact_vecs is None or k >= len(fact_vecs):
                break
            f_node = BrainNode(
                node_id=f"{episode.episode_id}:fact{k}",
                text=mem_text,
                tier="ltm",
                created_ts=episode.timestamp + 1.0 + 0.01 * k,
                last_accessed_ts=episode.timestamp + 1.0 + 0.01 * k,
                seq_order=self._n_base,
                session_id=episode.session_id,
                work_mode=episode.work_mode,
                workspace=episode.workspace,
                valence=0.92,
                pinned=bool(_PINNED_RULE_FOLDED_RE.search(fold_text(mem_text))),
                anchors=extract_anchors(f"{mem_text} {episode.workspace}"),
                source_sessions=[episode.session_id] if episode.session_id else [],
                parent_episode_id=episode.episode_id,
            )
            inserted.append(self._insert_node(f_node, fact_vecs[k]))

        self._turns_since_sleep += 1
        if auto_sleep_every > 0 and self._turns_since_sleep >= auto_sleep_every:
            self.consolidate(now_ts=episode.timestamp, embed_fn=embed_fn)
        return inserted

    def ingest_markdown_facts(
        self,
        facts: list[MarkdownFact],
        vecs: np.ndarray,
        *,
        fallback_ts: float | None = None,
    ) -> int:
        base_ts = fallback_ts if fallback_ts is not None else min(
            (n.created_ts for n in self.nodes[: self._n_base]), default=time.time()
        )
        added = 0
        for idx_f, mf in enumerate(facts):
            parsed = _parse_date_hint(mf.date_hint)
            ts = (parsed + mf.line_no * 60.0) if parsed else (base_ts + mf.line_no * 60.0)
            if mf.scope == "global":
                mode, ws = "global", ""
            elif mf.scope.startswith("project:"):
                mode, ws = "development", mf.scope.split(":", 1)[1]
            else:
                mode, ws = mf.scope.replace("mode:", ""), ""
            node = BrainNode(
                node_id=mf.fact_id,
                text=mf.text,
                tier="ltm",
                created_ts=ts,
                last_accessed_ts=ts,
                seq_order=self._n_base,
                session_id="",
                work_mode=mode,
                workspace=ws,
                valence=0.88,
                pinned=(mf.scope == "global" and bool(_PINNED_RULE_FOLDED_RE.search(fold_text(mf.text)))),
                anchors=extract_anchors(f"{mf.text} {ws}"),
                source_sessions=[],
                parent_episode_id=mf.fact_id,
            )
            before = self._n_base
            self._insert_node(node, vecs[idx_f])
            if self._n_base > before:
                added += 1
        return added

    # -- privacy-safe session deletion purge --------------------------------
    def purge_session(
        self,
        session_id: str,
        *,
        embed_fn: Callable[[list[str]], np.ndarray] | None = None,
    ) -> int:
        """Permanently remove all nodes originating from `session_id` and compact indices."""
        self.indexed_sessions.pop(session_id, None)
        if not session_id or session_id not in self.session_nodes:
            return 0
        drop_set = {i for i in range(self._n_base) if self.nodes[i].session_id == session_id}
        if not drop_set:
            self.session_nodes.pop(session_id, None)
            return 0

        self._remove_existing_hubs()
        keep_old = [i for i in range(self._n_base) if i not in drop_set]
        old_to_new = {old_i: new_i for new_i, old_i in enumerate(keep_old)}

        new_nodes: list[BrainNode] = []
        new_cap = max(256, len(keep_old))
        new_vecs = np.zeros((new_cap, self.dim), dtype=np.float16)
        new_adj: list[dict[int, float]] = [{} for _ in range(len(keep_old))]

        for new_i, old_i in enumerate(keep_old):
            nd = self.nodes[old_i]
            nd.seq_order = new_i
            nd.community_id = -1
            new_nodes.append(nd)
            new_vecs[new_i] = self._vec_buf[old_i]

        for new_u, old_u in enumerate(keep_old):
            for old_v, w in self.adj[old_u].items():
                new_v = old_to_new.get(old_v)
                if new_v is not None and new_v != new_u:
                    new_adj[new_u][new_v] = w

        new_direct: dict[int, int] = {}
        for old_a, old_b in self.direct_supersedes.items():
            na, nb = old_to_new.get(old_a), old_to_new.get(old_b)
            if na is not None and nb is not None:
                new_direct[na] = nb

        self.nodes = new_nodes
        self._n_base = len(new_nodes)
        self._vec_buf = new_vecs
        self._vec_cap = new_cap
        self._n_vecs = len(new_nodes)
        self.adj = new_adj
        self.direct_supersedes = new_direct

        # Rebuild secondary lookup structures cleanly
        self.id_to_idx = {nd.node_id: i for i, nd in enumerate(self.nodes)}
        self.anchor_postings = defaultdict(set)
        self.session_nodes = defaultdict(list)
        self.workspace_hi_nodes = defaultdict(list)
        self._fact_norm_index = {}
        for i, nd in enumerate(self.nodes):
            for tok in nd.anchors:
                self.anchor_postings[tok].add(i)
            if nd.session_id:
                self.session_nodes[nd.session_id].append(i)
            if nd.workspace and nd.valence >= 0.65 and not nd.archived:
                self.workspace_hi_nodes[nd.workspace].append(i)
            if nd.is_fact:
                self._fact_norm_index[_norm_fact_key(nd.text)] = i

        self._resolve_supersede_chains()
        if self._n_base >= 3:
            self.consolidate(apply_decay=False, embed_fn=embed_fn)
        else:
            self._rebuild_csr()
        return len(drop_set)

    # -- Digital Sleep consolidation ----------------------------------------
    def _remove_existing_hubs(self) -> None:
        while len(self.nodes) > self._n_base:
            idx = len(self.nodes) - 1
            old = self.nodes.pop()
            self.id_to_idx.pop(old.node_id, None)
            self._clear_node_edges(idx)
            self.adj.pop()
            for tok in old.anchors:
                postings = self.anchor_postings.get(tok)
                if postings is not None:
                    postings.discard(idx)
            self._n_vecs -= 1
        self._csr_dirty = True

    def _detect_sparse_communities(self) -> list[list[int]]:
        active_set = {
            i for i in range(self._n_base)
            if not self.nodes[i].archived and i not in self.supersedes_map
        }
        if len(active_set) < 3:
            return []
        seeds = sorted(
            active_set,
            key=lambda i: (
                1 if self.nodes[i].is_fact else 0,
                round(self.nodes[i].valence, 2),
                len(self.adj[i]),
                round(self.nodes[i].created_ts, 0),
                -i,
            ),
            reverse=True,
        )
        assigned: set[int] = set()
        communities: list[list[int]] = []

        for seed in seeds:
            if seed in assigned or self.nodes[seed].valence < 0.50 or not self.adj[seed]:
                continue
            members = [seed]
            member_set = {seed}
            centroid = self._vec_buf[seed].astype(np.float32).copy()
            frontier = {nb: w for nb, w in self.adj[seed].items() if nb in active_set and nb not in assigned}

            while frontier and len(members) < self.max_community_size:
                c_norm = centroid / max(float(np.linalg.norm(centroid)), 1e-9)
                best_nb = -1
                best_score = -1.0
                for nb, edge_w in frontier.items():
                    cos_c = float(np.dot(self._vec_buf[nb].astype(np.float32), c_norm))
                    if cos_c < 0.50 and edge_w < 0.72:
                        continue
                    score = 0.55 * cos_c + 0.45 * min(1.0, edge_w)
                    if score > best_score:
                        best_score = score
                        best_nb = nb
                if best_nb < 0 or best_score < 0.54:
                    break
                members.append(best_nb)
                member_set.add(best_nb)
                del frontier[best_nb]
                centroid += self._vec_buf[best_nb].astype(np.float32)
                for nb2, w2 in self.adj[best_nb].items():
                    if nb2 in active_set and nb2 not in assigned and nb2 not in member_set:
                        frontier[nb2] = frontier.get(nb2, 0.0) + 0.65 * w2

            if len(members) >= 3:
                assigned.update(members)
                communities.append(sorted(members))
        return communities

    def consolidate(
        self,
        *,
        now_ts: float | None = None,
        apply_decay: bool = True,
        embed_fn: Callable[[list[str]], np.ndarray] | None = None,
    ) -> dict:
        t0 = time.perf_counter()
        self._sleep_cycles += 1
        self._turns_since_sleep = 0
        now = now_ts if now_ts is not None else max(
            (n.created_ts for n in self.nodes[: self._n_base]), default=time.time()
        )
        self._remove_existing_hubs()

        promoted = 0
        archived = 0
        for i in range(self._n_base):
            nd = self.nodes[i]
            nd.community_id = -1
            if i in self.supersedes_map:
                continue
            if nd.tier == "stm" and (nd.reinforcements >= 2 or nd.access_count >= 2 or nd.valence >= 0.65):
                nd.tier = "ltm"
                promoted += 1
            if apply_decay and nd.tier == "stm" and not nd.pinned:
                is_trivial = (nd.valence <= 0.25) or (len(nd.text) < 220)
                if (is_trivial and nd.access_count == 0 and nd.reinforcements <= 1
                        and nd.retention(now) < self.archive_retention_threshold):
                    if not nd.archived:
                        nd.archived = True
                        self._clear_node_edges(i)
                        archived += 1

        hubs_created = 0
        if self.enable_second_order:
            communities = self._detect_sparse_communities()
            pending: list[tuple[BrainNode, list[int], np.ndarray]] = []
            for c_idx, members in enumerate(communities):
                for m in members:
                    self.nodes[m].community_id = c_idx
                sessions = sorted({self.nodes[m].session_id for m in members if self.nodes[m].session_id})
                hi_members = [m for m in members if self.nodes[m].valence >= 0.50]
                if len(hi_members) < 2:
                    continue
                candidates = sorted(
                    hi_members,
                    key=lambda m: (
                        1 if self.nodes[m].is_fact else 0,
                        round(self.nodes[m].valence, 3),
                        round(self.nodes[m].created_ts, 1),
                        -m,
                    ),
                    reverse=True,
                )
                chosen: list[int] = []
                seen_parents: set[str] = set()
                for c in candidates:
                    pid = self.nodes[c].parent_episode_id
                    if pid and pid in seen_parents:
                        continue
                    if chosen:
                        vc = self._vec_buf[c].astype(np.float32)
                        if max(float(np.dot(vc, self._vec_buf[p].astype(np.float32))) for p in chosen) >= 0.80:
                            continue
                    chosen.append(c)
                    if pid:
                        seen_parents.add(pid)
                    if len(chosen) >= 5:
                        break
                if len(chosen) < 2:
                    continue

                tok_scores: Counter[str] = Counter()
                for m in members:
                    wv = 0.5 + self.nodes[m].valence
                    for tok in sorted(self.nodes[m].anchors):
                        tok_scores[tok] += self._idf(tok) * wv
                top_theme = [t for t, _ in sorted(tok_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:6]]
                comm_key = f"comm_{c_idx}_{top_theme[0] if top_theme else c_idx}"

                facet_lines = [f"- {' '.join(self.nodes[c].text.split())[:165]}" for c in chosen]
                hub_text = (
                    f"[2ND-ORDER PATTERN | theme: {', '.join(top_theme)} | sessions: {len(sessions) or 1}]\n"
                    + "\n".join(facet_lines)
                )
                hub_anchors = set(top_theme)
                for c in chosen:
                    hub_anchors |= self.nodes[c].anchors

                ws_counts = Counter(self.nodes[m].workspace for m in members if self.nodes[m].workspace)
                mode_counts = Counter(self.nodes[m].work_mode for m in members if self.nodes[m].work_mode)
                weights = np.array([0.4 + self.nodes[m].valence for m in members], dtype=np.float32)
                centroid = (self._vec_buf[members].astype(np.float32) * weights[:, None]).sum(axis=0)
                centroid /= max(float(np.linalg.norm(centroid)), 1e-9)

                hub = BrainNode(
                    node_id=f"2nd:{comm_key}",
                    text=hub_text,
                    tier="second_order",
                    created_ts=max(self.nodes[m].created_ts for m in members),
                    last_accessed_ts=now,
                    seq_order=0,
                    session_id="",
                    work_mode=mode_counts.most_common(1)[0][0] if mode_counts else "discussion",
                    workspace=ws_counts.most_common(1)[0][0] if ws_counts else "",
                    valence=0.95,
                    reinforcements=len(members),
                    pinned=True,
                    anchors=hub_anchors,
                    source_sessions=sessions,
                    member_ids=[self.nodes[m].node_id for m in chosen],
                    community_id=c_idx,
                )
                pending.append((hub, members, centroid))

            if pending:
                h_vecs = None
                if embed_fn is not None:
                    try:
                        h_vecs = embed_fn([h.text for h, _, _ in pending])
                    except Exception:
                        h_vecs = None
                for i_h, (hub, members, centroid) in enumerate(pending):
                    if h_vecs is not None and i_h < len(h_vecs):
                        v = 0.65 * np.asarray(h_vecs[i_h], dtype=np.float32) + 0.35 * centroid
                        v /= max(float(np.linalg.norm(v)), 1e-9)
                    else:
                        v = centroid
                    h_idx = self._append_vec(v)
                    hub.seq_order = h_idx
                    self.nodes.append(hub)
                    self.id_to_idx[hub.node_id] = h_idx
                    self.adj.append({})
                    for tok in hub.anchors:
                        self.anchor_postings[tok].add(h_idx)
                    for m in members:
                        self._add_edge(h_idx, m, 0.85 if self.nodes[m].valence >= 0.70 else 0.50)
                    hubs_created += 1

                # Connect related 2nd-order hubs across communities (cortical hierarchy)
                hub_start = self._n_base
                if len(self.nodes) - hub_start >= 2:
                    inter_comm: Counter[tuple[int, int]] = Counter()
                    for u in range(self._n_base):
                        cu = self.nodes[u].community_id
                        if cu < 0:
                            continue
                        for v in self.adj[u]:
                            if v < self._n_base and u < v:
                                cv = self.nodes[v].community_id
                                if cv >= 0 and cv != cu:
                                    inter_comm[(cu, cv) if cu < cv else (cv, cu)] += 1
                    comm_to_hub = {self.nodes[h].community_id: h for h in range(hub_start, len(self.nodes))}
                    for (ca, cb), cnt in inter_comm.items():
                        if cnt >= 2 and ca in comm_to_hub and cb in comm_to_hub:
                            self._add_edge(comm_to_hub[ca], comm_to_hub[cb], min(0.75, 0.25 + 0.10 * cnt))

        self._rebuild_csr()
        return {
            "sleep_cycle": self._sleep_cycles,
            "promoted_ltm": promoted,
            "archived_stm": archived,
            "hubs_created": hubs_created,
            "sleep_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # -- recall -------------------------------------------------------------
    def _lexical_scores(self, query: str) -> np.ndarray:
        n = len(self.nodes)
        scores = np.zeros(n, dtype=np.float32)
        q_anchors = extract_anchors(query)
        if not q_anchors or n == 0:
            return scores
        q_total_idf = sum(self._idf(t) for t in q_anchors)
        if q_total_idf <= 0:
            return scores
        denom = max(q_total_idf, 3.0)
        for tok in q_anchors:
            postings = self.anchor_postings.get(tok)
            if not postings:
                continue
            idf_w = self._idf(tok)
            for idx in postings:
                scores[idx] += idf_w
        np.divide(scores, denom, out=scores)
        np.clip(scores, 0.0, 1.0, out=scores)
        return scores

    def recall(
        self,
        query: str,
        *,
        query_vec: np.ndarray,
        work_mode: str = "discussion",
        workspace: str = "",
        top_k: int = 5,
        max_tokens: int = 850,
        exclude_texts: Iterable[str] = (),
        now_ts: float | None = None,
        reinforce: bool = True,
    ) -> RecallResult:
        t0 = time.perf_counter()
        n = len(self.nodes)
        if n == 0 or self._n_base == 0:
            return RecallResult([], 0.0, 0, {"gate": "empty"})

        now = now_ts if now_ts is not None else max(
            (nd.created_ts for nd in self.nodes[: self._n_base]), default=time.time()
        )
        q_vec = np.asarray(query_vec, dtype=np.float32)
        cos_scores = self._dot_all(q_vec)
        lex_scores = self._lexical_scores(query)

        archived_mask = np.array([nd.archived for nd in self.nodes], dtype=bool)
        if np.any(archived_mask):
            cos_scores[archived_mask] = -1.0
            lex_scores[archived_mask] = 0.0

        base_mask = np.array(
            [(i < self._n_base) and (not self.nodes[i].archived) for i in range(n)],
            dtype=bool,
        )
        base_cos = cos_scores[base_mask] if np.any(base_mask) else cos_scores
        max_cos = float(np.max(base_cos)) if base_cos.size else -1.0
        max_lex = float(np.max(lex_scores)) if lex_scores.size else 0.0
        mean_cos = float(np.mean(base_cos)) if base_cos.size else 0.0
        std_cos = float(np.std(base_cos)) + 1e-6 if base_cos.size else 1.0
        z_cos = (max_cos - mean_cos) / std_cos

        gate_pass = (
            (max_cos >= self.min_cos_gate and z_cos >= self.min_z_gate)
            or (max_cos >= (self.min_cos_gate - 0.05) and max_lex >= 0.40 and z_cos >= 1.8)
            or (max_cos >= (self.min_cos_gate + 0.06))
        )
        if not gate_pass:
            return RecallResult(
                items=[],
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                injected_tokens=0,
                debug={
                    "gate": "closed",
                    "max_cos": round(max_cos, 4),
                    "z_cos": round(z_cos, 2),
                    "max_lex": round(max_lex, 3),
                },
            )

        seed_floor = max(0.38, mean_cos + 1.35 * std_cos)
        raw_seed = cos_scores + 0.20 * lex_scores
        if workspace:
            ws_low = Path(workspace).name.lower() if ("\\" in workspace or "/" in workspace) else workspace.lower()
            for i, nd in enumerate(self.nodes):
                if nd.workspace and nd.workspace.lower() == ws_low and not nd.archived:
                    raw_seed[i] += 0.05

        seed = np.zeros(n, dtype=np.float32)
        k_seed = min(64, n)
        top_seeds = np.argpartition(-raw_seed, k_seed - 1)[:k_seed] if n > k_seed else np.arange(n)
        for raw_i in top_seeds:
            i = int(raw_i)
            val = float(raw_seed[i])
            if val >= seed_floor and not self.nodes[i].archived:
                seed[i] = val - seed_floor + 0.14

        if self.enable_superseding and self.supersedes_map:
            for old_i, new_j in self.supersedes_map.items():
                if seed[old_i] > 0:
                    seed[new_j] = max(seed[new_j], seed[old_i] * 1.12)
                    seed[old_i] = 0.0

        if self.enable_spreading:
            a = self.spread_alpha
            hop1 = self._csr_propagate(seed)
            hop2 = self._csr_propagate(hop1)
            act = (1.0 - a) * seed + (0.72 * a) * hop1 + (0.28 * a) * hop2
        else:
            act = seed.copy()

        if self.enable_superseding and self.supersedes_map:
            for old_i, new_j in self.supersedes_map.items():
                if act[old_i] > 0:
                    act[new_j] += act[old_i] * 0.50
                    act[old_i] = 0.0
        if np.any(archived_mask):
            act[archived_mask] = 0.0

        k_cand = min(64, n)
        top_cands = np.argpartition(-act, k_cand - 1)[:k_cand] if n > k_cand else np.arange(n)
        for raw_i in top_cands:
            i = int(raw_i)
            if act[i] <= 0:
                continue
            nd = self.nodes[i]
            tier_w = 1.08 if nd.tier == "second_order" else (1.12 if nd.is_fact else 0.94)
            val_w = 0.86 + 0.18 * nd.valence
            ret_w = 0.90 + 0.10 * nd.retention(now)
            mode_w = 1.03 if (nd.work_mode in (work_mode, "global")) else 1.0
            act[i] *= tier_w * val_w * ret_w * mode_w

        ranked = sorted((int(i) for i in top_cands if act[i] > 0.05), key=lambda i: -float(act[i]))
        if not ranked:
            return RecallResult([], (time.perf_counter() - t0) * 1000.0, 0, {"gate": "empty"})

        exclude_norms = {_norm_fact_key(t)[:72] for t in exclude_texts if t}
        best_act = float(act[ranked[0]])
        rel_cut = max(0.09, best_act * 0.42)
        chosen_idxs: list[int] = []
        seen_parents: set[str] = set()
        items: list[RecalledMemory] = []
        used_tokens = 0

        for idx in ranked:
            sc = float(act[idx])
            if sc < rel_cut:
                break
            if self.enable_superseding and idx in self.supersedes_map:
                continue
            nd = self.nodes[idx]
            if nd.is_fact and _norm_fact_key(nd.text)[:72] in exclude_norms:
                continue
            if nd.parent_episode_id and nd.parent_episode_id in seen_parents:
                continue
            if chosen_idxs:
                vi = self._vec_buf[idx].astype(np.float32)
                if max(float(np.dot(vi, self._vec_buf[p].astype(np.float32))) for p in chosen_idxs) >= 0.86:
                    continue

            cap = 960 if nd.tier == "second_order" else 560
            snippet = nd.text[:cap]
            item_toks = estimate_tokens(snippet)
            if items and (used_tokens + item_toks > max_tokens):
                continue

            chosen_idxs.append(idx)
            if nd.parent_episode_id:
                seen_parents.add(nd.parent_episode_id)
            if nd.tier == "second_order" and nd.member_ids:
                for mid in nd.member_ids:
                    m_idx = self.id_to_idx.get(mid)
                    if m_idx is not None and self.nodes[m_idx].parent_episode_id:
                        seen_parents.add(self.nodes[m_idx].parent_episode_id)
            used_tokens += item_toks

            items.append(RecalledMemory(
                item_id=nd.node_id,
                text=snippet,
                score=sc,
                tier=nd.tier,
                source_sessions=list(nd.source_sessions),
                timestamp=nd.created_ts,
                why=f"tier={nd.tier}, act={sc:.3f}, cos={cos_scores[idx]:.2f}, lex={lex_scores[idx]:.2f}",
            ))
            if len(items) >= top_k:
                break

        if reinforce and chosen_idxs:
            for idx in chosen_idxs:
                self.nodes[idx].access_count += 1
                self.nodes[idx].last_accessed_ts = now
            for a_pos in range(len(chosen_idxs)):
                for b_pos in range(a_pos + 1, len(chosen_idxs)):
                    u, v = chosen_idxs[a_pos], chosen_idxs[b_pos]
                    if u < self._n_base and v < self._n_base:
                        cur = self.adj[u].get(v, 0.0)
                        self._add_edge(u, v, min(0.95, max(0.35, cur + 0.05)))

        return RecallResult(
            items=items,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            injected_tokens=used_tokens,
            debug={
                "gate": "open",
                "max_cos": round(max_cos, 4),
                "z_cos": round(z_cos, 2),
                "max_lex": round(max_lex, 3),
                "best_act": round(best_act, 4),
            },
        )

    @staticmethod
    def format_context_block(result: RecallResult) -> str:
        """Render recalled memories as a compact dynamic context section."""
        if not result.items:
            return ""
        lines = [
            "## RECALLED ASSOCIATIVE MEMORY",
            "Relevant episodes, verified facts, and cross-session patterns recalled from earlier work. "
            "Use them when helpful; prefer the current user request if anything conflicts.",
        ]
        for it in result.items:
            tag = "PATTERN" if it.tier == "second_order" else ("FACT" if it.tier == "ltm" else "EPISODE")
            lines.append(f"- [{tag}] {it.text.strip()}")
        return "\n".join(lines)

    # -- inspection & persistence -------------------------------------------
    def summary_stats(self) -> dict:
        n_edges = sum(len(d) for d in self.adj) // 2
        return {
            "total_nodes": len(self.nodes),
            "stm_active": sum(1 for i in range(self._n_base) if self.nodes[i].tier == "stm" and not self.nodes[i].archived and i not in self.supersedes_map),
            "ltm_active": sum(1 for i in range(self._n_base) if self.nodes[i].tier == "ltm" and not self.nodes[i].archived and i not in self.supersedes_map),
            "second_order_hubs": len(self.nodes) - self._n_base,
            "superseded": len(self.supersedes_map),
            "archived": sum(1 for i in range(self._n_base) if self.nodes[i].archived),
            "graph_edges": n_edges,
            "indexed_sessions": len(self.indexed_sessions),
            "vec_ram_mb": round(self._n_vecs * self.dim * 2 / (1024 * 1024), 2),
            "sleep_cycles": self._sleep_cycles,
        }

    def overview_payload(self) -> dict:
        hubs = [
            {
                "id": nd.node_id,
                "text": nd.text,
                "members": len(nd.member_ids),
                "sessions": len(nd.source_sessions),
                "work_mode": nd.work_mode,
                "workspace": nd.workspace,
            }
            for nd in self.nodes[self._n_base :]
        ]
        superseded = [
            {
                "older_id": self.nodes[oi].node_id,
                "older_text": self.nodes[oi].text[:240],
                "newer_id": self.nodes[ni].node_id,
                "newer_text": self.nodes[ni].text[:240],
            }
            for oi, ni in sorted(self.supersedes_map.items())
        ]
        return {
            "stats": self.summary_stats(),
            "hubs": hubs,
            "superseded": superseded,
            "conflicts": self.ambiguous_conflict_candidates(limit=10),
        }

    def save(self, path: Path) -> dict:
        t0 = time.perf_counter()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        if tmp.exists():
            tmp.unlink()

        with closing(sqlite3.connect(tmp)) as con:
            con.execute("PRAGMA journal_mode=DELETE")
            con.execute("PRAGMA synchronous=OFF")
            con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
            con.execute(
                "CREATE TABLE nodes ("
                "  idx INTEGER PRIMARY KEY, node_id TEXT UNIQUE NOT NULL, text TEXT NOT NULL,"
                "  tier TEXT NOT NULL, created_ts REAL NOT NULL, last_accessed_ts REAL NOT NULL,"
                "  seq_order INTEGER NOT NULL, session_id TEXT, work_mode TEXT, workspace TEXT,"
                "  valence REAL, reinforcements INTEGER, access_count INTEGER, pinned INTEGER,"
                "  archived INTEGER, anchors_json TEXT, source_sessions_json TEXT,"
                "  member_ids_json TEXT, superseded_by TEXT, continues_session TEXT,"
                "  parent_episode_id TEXT, community_id INTEGER, vec_f16 BLOB NOT NULL)"
            )
            con.execute("CREATE TABLE edges (u INTEGER NOT NULL, v INTEGER NOT NULL, w REAL NOT NULL, PRIMARY KEY(u, v))")
            con.execute("CREATE TABLE direct_supersedes (old_idx INTEGER PRIMARY KEY, new_idx INTEGER NOT NULL)")
            con.execute("CREATE TABLE rejected_supersedes (old_id TEXT NOT NULL, new_id TEXT NOT NULL, PRIMARY KEY(old_id, new_id))")
            con.execute("CREATE TABLE indexed_sessions (session_id TEXT PRIMARY KEY, mtime REAL NOT NULL)")

            con.executemany("INSERT INTO meta VALUES (?, ?)", [
                ("version", SCHEMA_VERSION),
                ("saved_at", str(time.time())),
                ("dim", str(self.dim)),
                ("sleep_cycles", str(self._sleep_cycles)),
                ("min_cos_gate", str(self.min_cos_gate)),
                ("min_z_gate", str(self.min_z_gate)),
                ("spread_alpha", str(self.spread_alpha)),
            ])
            node_rows = [
                (
                    i, nd.node_id, nd.text, nd.tier, nd.created_ts, nd.last_accessed_ts, nd.seq_order,
                    nd.session_id, nd.work_mode, nd.workspace, nd.valence, nd.reinforcements,
                    nd.access_count, int(nd.pinned), int(nd.archived),
                    json.dumps(sorted(nd.anchors), ensure_ascii=False),
                    json.dumps(nd.source_sessions, ensure_ascii=False),
                    json.dumps(nd.member_ids, ensure_ascii=False),
                    nd.superseded_by, nd.continues_session, nd.parent_episode_id,
                    nd.community_id, self._vec_buf[i].tobytes(),
                )
                for i, nd in enumerate(self.nodes)
            ]
            con.executemany(
                "INSERT INTO nodes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                node_rows,
            )
            edge_rows = [
                (u, v, float(w))
                for u, nbs in enumerate(self.adj)
                for v, w in nbs.items()
                if u < v
            ]
            con.executemany("INSERT INTO edges VALUES (?,?,?)", edge_rows)
            con.executemany("INSERT INTO direct_supersedes VALUES (?,?)", list(self.direct_supersedes.items()))
            con.executemany("INSERT INTO rejected_supersedes VALUES (?,?)", list(self.rejected_supersedes))
            con.executemany("INSERT INTO indexed_sessions VALUES (?,?)", list(self.indexed_sessions.items()))
            con.commit()

        tmp.replace(path)
        return {
            "path": str(path),
            "size_kb": round(path.stat().st_size / 1024.0, 1),
            "nodes": len(self.nodes),
            "edges": len(edge_rows),
            "save_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    @classmethod
    def load(cls, path: Path) -> "CognitiveBrain":
        path = Path(path)
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as con:
            meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
            dim = int(meta.get("dim", str(DEFAULT_DIM)))
            brain = cls(
                dim=dim,
                min_cos_gate=float(meta.get("min_cos_gate", "0.49")),
                min_z_gate=float(meta.get("min_z_gate", "2.0")),
                spread_alpha=float(meta.get("spread_alpha", "0.34")),
            )
            brain._sleep_cycles = int(meta.get("sleep_cycles", "0"))
            rows = con.execute("SELECT * FROM nodes ORDER BY idx ASC").fetchall()
            n = len(rows)
            brain._vec_cap = max(256, n)
            brain._vec_buf = np.zeros((brain._vec_cap, dim), dtype=np.float16)
            brain._n_vecs = n
            brain.adj = [{} for _ in range(n)]

            for r in rows:
                idx = int(r[0])
                anchors = set(json.loads(r[15]))
                nd = BrainNode(
                    node_id=r[1], text=r[2], tier=r[3],
                    created_ts=float(r[4]), last_accessed_ts=float(r[5]), seq_order=int(r[6]),
                    session_id=r[7] or "", work_mode=r[8] or "discussion", workspace=r[9] or "",
                    valence=float(r[10]), reinforcements=int(r[11]), access_count=int(r[12]),
                    pinned=bool(r[13]), archived=bool(r[14]),
                    anchors=anchors, source_sessions=json.loads(r[16]), member_ids=json.loads(r[17]),
                    superseded_by=r[18], continues_session=r[19] or "", parent_episode_id=r[20] or "",
                    community_id=int(r[21]),
                )
                brain.nodes.append(nd)
                brain.id_to_idx[nd.node_id] = idx
                brain._vec_buf[idx] = np.frombuffer(r[22], dtype=np.float16)
                for tok in anchors:
                    brain.anchor_postings[tok].add(idx)
                if nd.session_id:
                    brain.session_nodes[nd.session_id].append(idx)
                if nd.workspace and nd.valence >= 0.65 and not nd.archived:
                    brain.workspace_hi_nodes[nd.workspace].append(idx)
                if nd.is_fact:
                    brain._fact_norm_index[_norm_fact_key(nd.text)] = idx

            for u, v, w in con.execute("SELECT u, v, w FROM edges"):
                ui, vi, wf = int(u), int(v), float(w)
                brain.adj[ui][vi] = wf
                brain.adj[vi][ui] = wf

            brain.direct_supersedes = {int(a): int(b) for a, b in con.execute("SELECT old_idx, new_idx FROM direct_supersedes")}
            brain.rejected_supersedes = {(str(a), str(b)) for a, b in con.execute("SELECT old_id, new_id FROM rejected_supersedes")}
            try:
                brain.indexed_sessions = {str(a): float(b) for a, b in con.execute("SELECT session_id, mtime FROM indexed_sessions")}
            except sqlite3.OperationalError:
                brain.indexed_sessions = {}

            brain._n_base = sum(1 for nd in brain.nodes if nd.tier != "second_order")
            brain._resolve_supersede_chains()
            brain._rebuild_csr()
        return brain


# ---------------------------------------------------------------------------
# Process-wide per-root service + background CPU worker
# ---------------------------------------------------------------------------

class _BrainSlot:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()
        self.brain: CognitiveBrain | None = None
        self.preparing: bool = False
        self.backfill_done: int = 0
        self.backfill_total: int = 0
        self.error: str = ""
        self.closed: bool = False


_slots_guard = threading.Lock()
_slots: dict[str, _BrainSlot] = {}
_queue_lock = threading.Lock()
_queue: list[tuple] = []
_worker: threading.Thread | None = None


def _slot_key(cfg: Config) -> tuple[str, Path]:
    p = cfg.cognitive_brain_path().resolve()
    return str(p).lower(), p


def _get_slot(cfg: Config) -> _BrainSlot:
    key, path = _slot_key(cfg)
    with _slots_guard:
        slot = _slots.get(key)
        if slot is None:
            slot = _BrainSlot(path)
            _slots[key] = slot
        return slot


def _load_brain_locked(slot: _BrainSlot) -> CognitiveBrain:
    if slot.brain is not None:
        return slot.brain
    if slot.path.is_file():
        try:
            slot.brain = CognitiveBrain.load(slot.path)
            return slot.brain
        except Exception:
            pass
    slot.brain = CognitiveBrain()
    return slot.brain


def _embed_available_for_recall(cfg: Config) -> bool:
    """True when embeddings can run quickly without blocking on a cold download/launch."""
    from harness import embedding_server
    # Allow unittest patches of embed_texts to run even without a real GGUF on disk.
    fn = embedding_server.embed_texts
    if getattr(fn, "__module__", "") != "harness.embedding_server":
        return True
    if not cfg.embeddings_model_ready():
        return False
    exe = cfg.llama_server_exe()
    if exe is None or not exe.is_file():
        return False
    return embedding_server.health(cfg, timeout=0.35)


def _embed_fn(cfg: Config) -> Callable[[list[str]], np.ndarray]:
    from harness import embedding_server
    return lambda texts: embedding_server.embed_texts(cfg, texts)


def _enqueue(task: tuple) -> None:
    global _worker
    with _queue_lock:
        if task not in _queue:
            _queue.append(task)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_worker_loop, name="cognitive-memory-worker", daemon=True)
            _worker.start()


def _worker_loop() -> None:
    while True:
        with _queue_lock:
            task = _queue.pop(0) if _queue else None
        if task is None:
            return
        kind = task[0]
        cfg: Config = task[1]
        slot = _get_slot(cfg)
        if slot.closed:
            continue
        try:
            if kind == "prepare":
                _do_prepare_and_backfill(cfg, slot, allow_download=bool(task[2]))
            elif kind == "ingest_session":
                _do_ingest_session(cfg, slot, str(task[2]))
            elif kind == "purge_session":
                _do_purge_session(cfg, slot, str(task[2]))
            elif kind == "sync_md":
                _do_sync_markdown(cfg, slot, task[2])
        except Exception as exc:
            slot.error = f"{type(exc).__name__}: {exc}"


def _ensure_embeddings_ready(cfg: Config, slot: _BrainSlot, *, allow_download: bool) -> bool:
    from harness import embedding_server
    fn = embedding_server.embed_texts
    if getattr(fn, "__module__", "") != "harness.embedding_server":
        return True
    exe = cfg.llama_server_exe()
    if exe is None or not exe.is_file():
        return False
    if not cfg.embeddings_model_ready():
        if not allow_download:
            return False
        from harness.model_catalog import EMBEDDINGS_BGE_M3
        from harness.model_files import download_pinned_model
        slot.preparing = True
        try:
            download_pinned_model(cfg.path("paths.models_dir"), EMBEDDINGS_BGE_M3)
        finally:
            slot.preparing = False
    if not cfg.embeddings_model_ready():
        return False
    return bool(embedding_server.ensure_started(cfg))


def _read_session_files(cfg: Config, session_id: str) -> tuple[dict, list[dict], float] | None:
    sdir = cfg.path("paths.sessions_dir") / session_id
    msgs_p = sdir / "messages.jsonl"
    if not msgs_p.is_file():
        return None
    meta_p = sdir / "meta.json"
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        msgs: list[dict] = []
        for line in msgs_p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                msgs.append(json.loads(line))
            except ValueError:
                continue
        return meta, msgs, msgs_p.stat().st_mtime
    except OSError:
        return None


def _ingest_session_into_brain(cfg: Config, brain: CognitiveBrain, session_id: str) -> bool:
    loaded = _read_session_files(cfg, session_id)
    if loaded is None:
        return False
    meta, msgs, mtime = loaded
    if brain.indexed_sessions.get(session_id, -1.0) >= mtime:
        return False
    episodes = extract_episodes_from_messages(session_id, meta, msgs)
    new_eps = [ep for ep in episodes if ep.episode_id not in brain.id_to_idx]
    if not new_eps:
        brain.indexed_sessions[session_id] = mtime
        return False

    embed = _embed_fn(cfg)
    ep_texts = [ep.compact_text(max_chars=1050) for ep in new_eps]
    fact_texts = [f for ep in new_eps for f in ep.memory_saves]
    ep_vecs = embed(ep_texts)
    fact_vecs = embed(fact_texts) if fact_texts else np.zeros((0, brain.dim), dtype=np.float32)

    f_cur = 0
    for i, ep in enumerate(new_eps):
        n_f = len(ep.memory_saves)
        f_slice = [fact_vecs[f_cur + k] for k in range(n_f)]
        f_cur += n_f
        brain.ingest_turn(ep, ep_vec=ep_vecs[i], fact_vecs=f_slice, auto_sleep_every=40, embed_fn=embed)
    brain.indexed_sessions[session_id] = mtime
    return True


def _do_prepare_and_backfill(cfg: Config, slot: _BrainSlot, *, allow_download: bool) -> None:
    if not _ensure_embeddings_ready(cfg, slot, allow_download=allow_download):
        return
    sessions_dir = cfg.path("paths.sessions_dir")
    session_ids: list[str] = []
    if sessions_dir.is_dir():
        pairs = []
        for d in sessions_dir.iterdir():
            mp = d / "messages.jsonl"
            if d.is_dir() and mp.is_file():
                pairs.append((mp.stat().st_mtime, d.name))
        session_ids = [sid for _, sid in sorted(pairs)]

    slot.backfill_total = len(session_ids)
    slot.backfill_done = 0
    changed = False
    embed = _embed_fn(cfg)

    with slot.lock:
        if slot.closed:
            return
        brain = _load_brain_locked(slot)
        for sid in session_ids:
            if slot.closed:
                return
            if _ingest_session_into_brain(cfg, brain, sid):
                changed = True
            slot.backfill_done += 1

        md_facts = collect_markdown_facts(cfg)
        if md_facts:
            md_vecs = embed([f.text for f in md_facts])
            if brain.ingest_markdown_facts(md_facts, md_vecs) > 0:
                changed = True

        # Prune sessions that were deleted while the app was closed
        live_set = set(session_ids)
        for gone in [sid for sid in list(brain.indexed_sessions) if sid not in live_set]:
            brain.purge_session(gone, embed_fn=embed)
            changed = True

        if changed or (brain._n_base >= 3 and len(brain.nodes) == brain._n_base):
            brain.consolidate(embed_fn=embed)
            brain.save(slot.path)
        slot.error = ""


def _do_ingest_session(cfg: Config, slot: _BrainSlot, session_id: str) -> None:
    if not _ensure_embeddings_ready(cfg, slot, allow_download=False):
        return
    with slot.lock:
        if slot.closed:
            return
        brain = _load_brain_locked(slot)
        if _ingest_session_into_brain(cfg, brain, session_id):
            if brain._n_base >= 3 and len(brain.nodes) == brain._n_base:
                brain.consolidate(embed_fn=_embed_fn(cfg))
            brain.save(slot.path)


def _do_purge_session(cfg: Config, slot: _BrainSlot, session_id: str) -> None:
    with slot.lock:
        if slot.closed:
            return
        brain = _load_brain_locked(slot)
        embed = _embed_fn(cfg) if _embed_available_for_recall(cfg) else None
        if brain.purge_session(session_id, embed_fn=embed) > 0:
            brain.save(slot.path)


def _do_sync_markdown(cfg: Config, slot: _BrainSlot, workspace: Path | None) -> None:
    if not _ensure_embeddings_ready(cfg, slot, allow_download=False):
        return
    with slot.lock:
        if slot.closed:
            return
        brain = _load_brain_locked(slot)
        facts = collect_markdown_facts(cfg, workspace)
        if not facts:
            return
        vecs = _embed_fn(cfg)([f.text for f in facts])
        if brain.ingest_markdown_facts(facts, vecs) > 0:
            brain.save(slot.path)


# ---------------------------------------------------------------------------
# Public harness API
# ---------------------------------------------------------------------------

def ensure_ready_async(cfg: Config, *, allow_download: bool = True) -> None:
    """Silently prepare bge-m3 and backfill existing sessions in the background."""
    if cfg.data.get("_cognitive_memory") is False:
        return
    _enqueue(("prepare", cfg, allow_download))


def request_turn_ingest(cfg: Config, session_id: str) -> None:
    """Queue asynchronous CPU ingestion of the latest completed turn."""
    if cfg.data.get("_cognitive_memory") is False or not session_id:
        return
    _enqueue(("ingest_session", cfg, session_id))


def request_session_purge(cfg: Config, session_id: str) -> None:
    """Remove all memory nodes from a deleted session."""
    if not session_id:
        return
    slot = _get_slot(cfg)
    with slot.lock:
        if slot.brain is not None or slot.path.is_file():
            brain = _load_brain_locked(slot)
            embed = _embed_fn(cfg) if _embed_available_for_recall(cfg) else None
            if brain.purge_session(session_id, embed_fn=embed) > 0:
                brain.save(slot.path)


def request_markdown_sync(cfg: Config, workspace: Path | None = None) -> None:
    if cfg.data.get("_cognitive_memory") is False:
        return
    _enqueue(("sync_md", cfg, Path(workspace) if workspace else None))


def superseded_fact_texts(cfg: Config) -> set[str]:
    """Return normalized prefixes of outdated facts to hide from static markdown context."""
    if cfg.data.get("_cognitive_memory") is False:
        return set()
    slot = _get_slot(cfg)
    with slot.lock:
        if slot.brain is None and not slot.path.is_file():
            return set()
        return _load_brain_locked(slot).superseded_fact_texts()


def recall_for_turn(
    cfg: Config,
    query: str,
    *,
    work_mode: str = "discussion",
    workspace: Path | None = None,
    exclude_texts: list[str] | tuple[str, ...] = (),
    top_k: int = 5,
    max_tokens: int = 850,
    reinforce: bool = True,
) -> RecallResult:
    """Fast, non-blocking CPU associative recall for a single incoming user turn."""
    if cfg.data.get("_cognitive_memory") is False or not (query or "").strip():
        return RecallResult([], 0.0, 0, {"gate": "disabled"})

    slot = _get_slot(cfg)
    with slot.lock:
        if slot.brain is None and not slot.path.is_file():
            return RecallResult([], 0.0, 0, {"gate": "empty"})
        brain = _load_brain_locked(slot)
        if brain._n_base == 0:
            return RecallResult([], 0.0, 0, {"gate": "empty"})

    if not _embed_available_for_recall(cfg):
        # Sidecar not yet warm (e.g. first seconds after launch) -> never block the user.
        if cfg.embeddings_model_ready():
            ensure_ready_async(cfg, allow_download=False)
        return RecallResult([], 0.0, 0, {"gate": "warming"})

    try:
        q_vec = _embed_fn(cfg)([query])[0]
    except Exception as exc:
        slot.error = f"{type(exc).__name__}: {exc}"
        return RecallResult([], 0.0, 0, {"gate": "error", "error": slot.error})

    ws_name = Path(workspace).name if workspace else ""
    with slot.lock:
        brain = _load_brain_locked(slot)
        return brain.recall(
            query,
            query_vec=q_vec,
            work_mode=work_mode,
            workspace=ws_name,
            top_k=top_k,
            max_tokens=max_tokens,
            exclude_texts=exclude_texts,
            reinforce=reinforce,
        )


def status_summary(cfg: Config) -> dict:
    """Cheap, non-blocking status snapshot for /api/state (never touches network)."""
    slot = _get_slot(cfg)
    stats = None
    with slot.lock:
        if slot.brain is not None:
            stats = slot.brain.summary_stats()
        elif slot.path.is_file():
            try:
                stats = _load_brain_locked(slot).summary_stats()
            except Exception:
                stats = None
    return {
        "model_ready": cfg.embeddings_model_ready(),
        "preparing": slot.preparing,
        "backfill": {"done": slot.backfill_done, "total": slot.backfill_total},
        "stats": stats or {"total_nodes": 0, "second_order_hubs": 0, "superseded": 0, "archived": 0},
        "error": slot.error,
    }


def overview(cfg: Config) -> dict:
    slot = _get_slot(cfg)
    with slot.lock:
        brain = _load_brain_locked(slot)
        payload = brain.overview_payload()
    payload["status"] = status_summary(cfg)
    return payload


def consolidate_now(cfg: Config) -> dict:
    slot = _get_slot(cfg)
    _do_prepare_and_backfill(cfg, slot, allow_download=False)
    with slot.lock:
        brain = _load_brain_locked(slot)
        embed = _embed_fn(cfg) if _embed_available_for_recall(cfg) else None
        sleep_stats = brain.consolidate(embed_fn=embed)
        save_stats = brain.save(slot.path)
        return {"sleep": sleep_stats, "save": save_stats, "overview": brain.overview_payload()}


def resolve_conflict(cfg: Config, action: str, older_id: str, newer_id: str = "") -> dict:
    slot = _get_slot(cfg)
    with slot.lock:
        brain = _load_brain_locked(slot)
        act = (action or "").strip().lower()
        if act == "supersede":
            ok = brain.apply_supersede(older_id, newer_id)
        elif act in ("restore", "reject", "keep_both"):
            ok = brain.reject_supersede(older_id, newer_id)
        else:
            raise ValueError(f"Unknown conflict action: {action!r}")
        if ok:
            embed = _embed_fn(cfg) if _embed_available_for_recall(cfg) else None
            if brain._n_base >= 3:
                brain.consolidate(apply_decay=False, embed_fn=embed)
            brain.save(slot.path)
        return {"ok": ok, "overview": brain.overview_payload()}


def reset_brain(cfg: Config) -> dict:
    slot = _get_slot(cfg)
    with slot.lock:
        slot.brain = CognitiveBrain()
        if slot.path.is_file():
            try:
                slot.path.unlink()
            except OSError:
                pass
    _do_prepare_and_backfill(cfg, slot, allow_download=False)
    return overview(cfg)


def shutdown_root(cfg: Config) -> None:
    """Release cached state for `cfg`'s root so tests and shutdown clean up cleanly."""
    key, _ = _slot_key(cfg)
    with _slots_guard:
        slot = _slots.pop(key, None)
    if slot is not None:
        slot.closed = True
        with slot.lock:
            slot.brain = None
    with _queue_lock:
        _queue[:] = [t for t in _queue if _slot_key(t[1])[0] != key]
