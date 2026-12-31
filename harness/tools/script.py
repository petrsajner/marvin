"""Sandboxed Python tool-batching over local JSON-RPC and lossless tool-output reader.

``run_tool_script`` lets a local model collapse 5-30 read-only tool calls (inspecting files,
documents, symbols, history, or web pages) into one turn without flooding the KV context with
intermediate outputs.

Security model (defense in depth):
1. Static AST pre-check rejects forbidden imports, dunder attribute traversal, and unsafe builtins.
2. Runs in an isolated Python child process with minimal environment (no host credentials).
3. Connects once to an ephemeral 127.0.0.1 TCP socket authenticated with a random per-run token.
4. Installs a CPython C-level ``sys.addaudithook`` before running script code, blocking all
   direct filesystem, OS, subprocess, socket, ctypes, and dynamic import escapes.
5. The parent RPC dispatcher executes ONLY explicitly allowlisted ``Risk.SAFE`` read-only tools
   registered in the active work mode, enforcing call limits, timeouts, and ``ctx.abort_flag``.
"""
from __future__ import annotations

import ast
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from harness.safety import Risk
from harness.tools.base import AgentContext, Tool, ToolOutcome, truncate

DEFAULT_SCRIPT_TIMEOUT = 30
MAX_SCRIPT_TIMEOUT = 120
DEFAULT_MAX_RPC_CALLS = 40
MAX_RPC_CALLS = 60
MAX_SCRIPT_CHARS = 30_000
MAX_RPC_LINE_BYTES = 4 * 1024 * 1024
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# Only strictly read-only, non-mutating tools may ever be exposed over the script RPC bridge.
ALLOWED_RPC_TOOLS = frozenset({
    "read_file",
    "list_dir",
    "find_files",
    "search_files",
    "search_project",
    "semantic_search",
    "read_document",
    "list_project_documents",
    "read_project_document",
    "find_symbol",
    "document_symbols",
    "find_references",
    "git_status",
    "git_diff",
    "git_log",
    "search_chat_history",
    "read_chat_history",
    "list_skills",
    "read_skill",
    "read_tool_output",
    "web_search",
    "web_fetch",
    "vividia_read",
})

# Pure data-processing stdlib modules allowed inside the sandboxed script.
ALLOWED_SCRIPT_IMPORTS = frozenset({
    "base64",
    "bisect",
    "collections",
    "copy",
    "csv",
    "datetime",
    "decimal",
    "difflib",
    "enum",
    "fnmatch",
    "fractions",
    "functools",
    "hashlib",
    "heapq",
    "io",
    "itertools",
    "json",
    "math",
    "operator",
    "pprint",
    "re",
    "statistics",
    "string",
    "textwrap",
    "typing",
    "urllib",
    "urllib.parse",
})

_FORBIDDEN_CALLS = frozenset({
    "__import__", "breakpoint", "compile", "delattr", "dir", "eval", "exec",
    "getattr", "globals", "help", "input", "locals", "open", "setattr", "vars",
})

_FORBIDDEN_ATTR_PREFIXES = ("__",)


def validate_script_ast(code: str) -> list[str]:
    """Statically validate script source before launching the sandbox subprocess."""
    errors: list[str] = []
    if not code or not code.strip():
        return ["Script code is empty."]
    if len(code) > MAX_SCRIPT_CHARS:
        return [f"Script exceeds maximum length of {MAX_SCRIPT_CHARS:,} characters."]
    try:
        tree = ast.parse(code, filename="<tool_script>", mode="exec")
    except SyntaxError as exc:
        return [f"SyntaxError at line {exc.lineno}: {exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".", 1)[0]
                if alias.name not in ALLOWED_SCRIPT_IMPORTS and root_mod not in ALLOWED_SCRIPT_IMPORTS:
                    errors.append(
                        f"Import '{alias.name}' is not allowed in run_tool_script. "
                        "Use pure stdlib modules (json, re, csv, math, collections, ...) and the built-in 'tools' object."
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root_mod = mod.split(".", 1)[0]
            if node.level or (mod not in ALLOWED_SCRIPT_IMPORTS and root_mod not in ALLOWED_SCRIPT_IMPORTS):
                errors.append(f"Import from '{mod}' is not allowed in run_tool_script.")
            if mod == "urllib":
                for alias in node.names:
                    if alias.name != "parse":
                        errors.append(f"Only 'urllib.parse' is allowed from urllib, not '{alias.name}'.")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith(_FORBIDDEN_ATTR_PREFIXES):
                errors.append(f"Access to dunder attribute '{node.attr}' is forbidden in run_tool_script.")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") and node.id not in ("__name__",):
                errors.append(f"Access to dunder name '{node.id}' is forbidden in run_tool_script.")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                errors.append(f"Call to '{node.func.id}()' is forbidden in run_tool_script.")
    return errors


# Child runner executed via `python -u -c <CHILD_RUNNER>` with config delivered on stdin.
_CHILD_RUNNER = r"""
import builtins
import io
import json
import socket
import sys

# 1. Read startup envelope from stdin (host, port, token, allowed_tools, allowed_imports, code).
_raw_cfg = sys.stdin.read()
_cfg = json.loads(_raw_cfg)
_port = int(_cfg["port"])
_token = str(_cfg["token"])
_allowed_tools = list(_cfg["tools"])
_allowed_imports = set(_cfg["imports"])
_code = str(_cfg["code"])

# 2. Pre-import allowed modules that might touch filesystem during initial import, then open RPC socket.
_preloaded = {}
for _mod_name in sorted(_allowed_imports):
    try:
        _preloaded[_mod_name] = __import__(_mod_name, fromlist=["*"])
    except Exception:
        pass

_sock = socket.create_connection(("127.0.0.1", _port), timeout=120.0)
_rfile = _sock.makefile("r", encoding="utf-8", errors="replace", newline="\n")
_wfile = _sock.makefile("w", encoding="utf-8", errors="replace", newline="\n")
_wfile.write(json.dumps({"auth": _token}) + "\n")
_wfile.flush()
_hello = json.loads(_rfile.readline() or "{}")
if not _hello.get("ok"):
    sys.stderr.write("RPC handshake failed.\n")
    sys.exit(2)

# 3. Install CPython C-level audit hook blocking all direct OS / FS / subprocess / network escapes.
_ALLOW_TOP_EXEC = True
_BLOCKED_PREFIXES = (
    "os.", "subprocess.", "shutil.", "socket.", "ctypes.", "winreg.",
    "webbrowser.", "urllib.", "http.", "ftplib.", "smtplib.", "ssl.",
    "tempfile.", "msvcrt.", "fcntl.", "pty.", "resource.", "signal.",
)
_BLOCKED_EXACT = frozenset({
    "open", "exec", "compile", "import", "sys.addaudithook", "sys.settrace", "sys.setprofile",
    "code.__new__",
})

def _audit_hook(event, args):
    global _ALLOW_TOP_EXEC
    if event == "exec" and _ALLOW_TOP_EXEC:
        _ALLOW_TOP_EXEC = False
        return
    if event == "import":
        mod = str(args[0]) if args else ""
        root = mod.split(".", 1)[0]
        if mod in _allowed_imports or root in _allowed_imports or mod in sys.modules:
            return
        raise PermissionError(f"Sandbox blocked import '{mod}'")
    if event in _BLOCKED_EXACT or any(event.startswith(p) for p in _BLOCKED_PREFIXES):
        raise PermissionError(f"Sandbox blocked operation '{event}'")

def _rpc_call(tool_name, kwargs):
    if tool_name not in _allowed_tools:
        raise ValueError(f"Tool '{tool_name}' is not available in run_tool_script. Available: {', '.join(_allowed_tools)}")
    payload = json.dumps({"tool": tool_name, "args": kwargs}, ensure_ascii=False)
    _wfile.write(payload + "\n")
    _wfile.flush()
    line = _rfile.readline()
    if not line:
        raise RuntimeError("Tool RPC connection closed.")
    resp = json.loads(line)
    if not resp.get("ok"):
        raise RuntimeError(str(resp.get("error") or "Tool call failed"))
    return resp.get("result", "")

class _ToolsBridge:
    def available(self):
        return list(_allowed_tools)

    def call(self, name, **kwargs):
        return _rpc_call(str(name), kwargs)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in _allowed_tools:
            raise AttributeError(
                f"Tool '{name}' is not available in run_tool_script. Available: {', '.join(_allowed_tools)}"
            )
        def _invoke(**kwargs):
            return _rpc_call(name, kwargs)
        _invoke.__name__ = name
        return _invoke

_SAFE_BUILTIN_NAMES = (
    "__build_class__",
    "abs", "all", "any", "ascii", "bin", "bool", "bytearray", "bytes", "callable",
    "chr", "complex", "dict", "divmod", "enumerate", "filter", "float", "format",
    "frozenset", "hash", "hex", "id", "int", "isinstance", "issubclass", "iter",
    "len", "list", "map", "max", "min", "next", "object", "oct", "ord", "pow",
    "print", "range", "repr", "reversed", "round", "set", "slice", "sorted",
    "str", "sum", "tuple", "type", "zip",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError", "RuntimeError",
    "StopIteration", "ZeroDivisionError", "AttributeError", "AssertionError", "LookupError",
    "True", "False", "None",
)

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0:
        raise ImportError("Relative imports are not allowed in run_tool_script.")
    root = name.split(".", 1)[0]
    if name not in _allowed_imports and root not in _allowed_imports:
        raise ImportError(f"Import '{name}' is not allowed in run_tool_script.")
    if name == "urllib" and fromlist:
        for item in fromlist:
            if item != "parse":
                raise ImportError(f"Only 'urllib.parse' is allowed from urllib, not '{item}'.")
    return _preloaded.get(name) or __import__(name, globals, locals, fromlist, 0)

_safe_builtins = {k: getattr(builtins, k) for k in _SAFE_BUILTIN_NAMES if hasattr(builtins, k)}
_safe_builtins["__import__"] = _safe_import

_tools_obj = _ToolsBridge()
_compiled = compile(_code, "<tool_script>", "exec")
_ns = {
    "__builtins__": _safe_builtins,
    "__name__": "__main__",
    "tools": _tools_obj,
    "marvin_tools": _tools_obj,
}

# Lock down the interpreter BEFORE executing untrusted script bytecode.
sys.addaudithook(_audit_hook)

try:
    exec(_compiled, _ns, _ns)
finally:
    try:
        _wfile.close()
        _rfile.close()
        _sock.close()
    except Exception:
        pass
"""


def _available_rpc_tools(ctx: AgentContext) -> list[str]:
    registry = getattr(ctx, "registry", None)
    if registry is None:
        return []
    out: list[str] = []
    for name in registry.names():
        if name not in ALLOWED_RPC_TOOLS:
            continue
        tool = registry.get(name)
        if tool is not None and tool.risk == Risk.SAFE:
            out.append(name)
    return sorted(out)


def _terminate_proc(proc: subprocess.Popen) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, timeout=5, creationflags=NO_WINDOW,
            )
        else:
            proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _minimal_child_env() -> dict[str, str]:
    """Pass only minimal OS/Python variables to the child so host secrets stay isolated."""
    keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "PATH", "PYTHONHOME", "PYTHONUTF8")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


class RunToolScriptTool(Tool):
    name = "run_tool_script"
    risk = Risk.SAFE
    description = (
        "Run a short sandboxed Python script that batches multiple read-only Marvin tools via the "
        "built-in `tools` RPC object (for example: `tools.find_files(pattern='*.pdf')`, "
        "`tools.read_document(path=...)`, `tools.read_file(path=...)`, `tools.search_files(...)`, "
        "`tools.find_symbol(...)`, `tools.web_fetch(...)`). Use this whenever you need to inspect, "
        "filter, or aggregate across many files, documents, or search results in ONE turn without "
        "filling the context window with intermediate outputs. Only printed output is returned. "
        "Pure stdlib data modules (re, json, csv, math, collections, datetime, ...) are available; "
        "direct filesystem, shell, and network access are blocked by the sandbox."
    )
    parameters = {
        "code": {
            "type": "string",
            "description": (
                "Python 3 script using `tools.<tool_name>(**kwargs)` (or `tools.available()`) and `print(...)` "
                "for the concise final summary."
            ),
        },
        "timeout": {
            "type": "integer",
            "description": f"Timeout in seconds (default {DEFAULT_SCRIPT_TIMEOUT}, max {MAX_SCRIPT_TIMEOUT}).",
        },
        "max_calls": {
            "type": "integer",
            "description": f"Maximum number of RPC tool calls allowed (default {DEFAULT_MAX_RPC_CALLS}, max {MAX_RPC_CALLS}).",
        },
    }
    required = ["code"]

    def run(
        self,
        ctx: AgentContext,
        code: str,
        timeout: int = DEFAULT_SCRIPT_TIMEOUT,
        max_calls: int = DEFAULT_MAX_RPC_CALLS,
    ) -> str:
        ast_errors = validate_script_ast(code)
        if ast_errors:
            return ToolOutcome("ERROR: Script rejected by sandbox:\n- " + "\n- ".join(ast_errors), status="error", tool=self.name)

        allowed = _available_rpc_tools(ctx)
        if not allowed:
            return ToolOutcome("ERROR: No read-only tools are bound for run_tool_script.", status="error", tool=self.name)

        timeout_s = max(5, min(int(timeout or DEFAULT_SCRIPT_TIMEOUT), MAX_SCRIPT_TIMEOUT))
        call_cap = max(1, min(int(max_calls or DEFAULT_MAX_RPC_CALLS), MAX_RPC_CALLS))
        token = secrets.token_hex(24)

        srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv_sock.bind(("127.0.0.1", 0))
        port = srv_sock.getsockname()[1]
        srv_sock.listen(1)
        srv_sock.settimeout(10.0)

        call_count = 0
        called_tools: list[str] = []
        stop_srv = threading.Event()

        def _serve_rpc() -> None:
            nonlocal call_count
            try:
                conn, _ = srv_sock.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(1.0)
                with conn.makefile("r", encoding="utf-8", errors="replace", newline="\n") as rfile, \
                        conn.makefile("w", encoding="utf-8", errors="replace", newline="\n") as wfile:
                    authed = False
                    while not stop_srv.is_set():
                        if ctx.abort_flag is not None and ctx.abort_flag.is_set():
                            break
                        try:
                            line = rfile.readline(MAX_RPC_LINE_BYTES)
                        except socket.timeout:
                            continue
                        except OSError:
                            break
                        if not line:
                            break
                        try:
                            req = json.loads(line)
                        except ValueError:
                            wfile.write(json.dumps({"ok": False, "error": "Invalid JSON RPC request"}) + "\n")
                            wfile.flush()
                            continue
                        if not authed:
                            if secrets.compare_digest(str(req.get("auth") or ""), token):
                                authed = True
                                wfile.write(json.dumps({"ok": True}) + "\n")
                                wfile.flush()
                            else:
                                wfile.write(json.dumps({"ok": False, "error": "Unauthorized"}) + "\n")
                                wfile.flush()
                                break
                            continue

                        tool_name = str(req.get("tool") or "")
                        tool_args = req.get("args") if isinstance(req.get("args"), dict) else {}
                        if tool_name not in allowed:
                            wfile.write(json.dumps({"ok": False, "error": f"Tool '{tool_name}' is not allowed in RPC."}) + "\n")
                            wfile.flush()
                            continue
                        if call_count >= call_cap:
                            wfile.write(json.dumps({"ok": False, "error": f"RPC call limit ({call_cap}) exceeded."}) + "\n")
                            wfile.flush()
                            continue
                        call_count += 1
                        called_tools.append(tool_name)
                        # Execute without spillover so the script gets complete raw data to filter.
                        res = ctx.registry.execute(tool_name, tool_args, ctx, spill=False)
                        wfile.write(json.dumps({"ok": True, "result": str(res)}, ensure_ascii=False) + "\n")
                        wfile.flush()

        rpc_thread = threading.Thread(target=_serve_rpc, name="marvin-tool-script-rpc", daemon=True)
        rpc_thread.start()

        envelope = json.dumps({
            "port": port,
            "token": token,
            "tools": allowed,
            "imports": sorted(ALLOWED_SCRIPT_IMPORTS),
            "code": code,
        }, ensure_ascii=False)

        t0 = time.perf_counter()
        proc = None
        aborted = False
        timed_out = False
        stdout_text = ""
        stderr_text = ""
        try:
            proc = subprocess.Popen(
                [sys.executable, "-u", "-c", _CHILD_RUNNER],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_minimal_child_env(),
                creationflags=NO_WINDOW,
            )
            assert proc.stdin is not None
            proc.stdin.write(envelope)
            proc.stdin.close()

            out_chunks: list[str] = []
            err_chunks: list[str] = []

            def _drain(stream, bucket):
                try:
                    data = stream.read()
                    if data:
                        bucket.append(data)
                except Exception:
                    pass

            t_out = threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True)
            t_err = threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True)
            t_out.start()
            t_err.start()

            deadline = time.perf_counter() + timeout_s
            while proc.poll() is None:
                if ctx.abort_flag is not None and ctx.abort_flag.is_set():
                    aborted = True
                    _terminate_proc(proc)
                    break
                if time.perf_counter() > deadline:
                    timed_out = True
                    _terminate_proc(proc)
                    break
                time.sleep(0.05)

            t_out.join(timeout=2.0)
            t_err.join(timeout=2.0)
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()
            stdout_text = "".join(out_chunks)
            stderr_text = "".join(err_chunks)
        finally:
            stop_srv.set()
            try:
                srv_sock.close()
            except OSError:
                pass
            rpc_thread.join(timeout=2.0)

        elapsed = time.perf_counter() - t0
        unique_tools = ", ".join(dict.fromkeys(called_tools)) if called_tools else "none"
        header = f"[run_tool_script: {call_count} RPC call(s) ({unique_tools}) in {elapsed:.2f}s]"

        if aborted:
            return ToolOutcome(f"{header}\nInterrupted by the user.", status="aborted", tool=self.name)
        if timed_out:
            body = truncate(stdout_text, 6000, "stdout") if stdout_text else ""
            return ToolOutcome(
                f"ERROR: {header} timed out after {timeout_s}s." + (f"\nPartial output:\n{body}" if body else ""),
                status="error", tool=self.name,
            )
        rc = proc.returncode if proc is not None else -1
        if rc != 0:
            err_preview = truncate(stderr_text.strip(), 6000, "stderr")
            out_preview = truncate(stdout_text.strip(), 4000, "stdout")
            parts = [f"ERROR: {header} exited with code {rc}."]
            if err_preview:
                parts.append(f"STDERR:\n{err_preview}")
            if out_preview:
                parts.append(f"STDOUT:\n{out_preview}")
            return ToolOutcome("\n\n".join(parts), status="error", tool=self.name)

        output = stdout_text.strip() or "(script completed with no printed output)"
        if stderr_text.strip():
            output += f"\n\n[stderr]\n{truncate(stderr_text.strip(), 2000, 'stderr')}"
        return ToolOutcome(f"{header}\n{output}", status="completed", tool=self.name)


class ReadToolOutputTool(Tool):
    name = "read_tool_output"
    risk = Risk.SAFE
    parallel_safe = True
    description = (
        "Inspect or search a large tool output that was saved to session tool-outputs/. "
        "Omit `name` to list saved outputs, pass `start_line`/`end_line` to read a slice, "
        "or pass `query` (substring or regex) to return matching lines with context."
    )
    parameters = {
        "name": {
            "type": "string",
            "description": "Filename (or 'tool-outputs/<filename>') reported in the truncation notice. Omit to list saved files.",
        },
        "start_line": {"type": "integer", "description": "1-based first line to read (default 1)."},
        "end_line": {"type": "integer", "description": "1-based last line to read (default 200)."},
        "query": {"type": "string", "description": "Optional case-insensitive regex or substring filter."},
        "max_matches": {"type": "integer", "description": "Maximum matching lines when query is set (default 80)."},
    }

    def run(
        self,
        ctx: AgentContext,
        name: str | None = None,
        start_line: int = 1,
        end_line: int = 200,
        query: str | None = None,
        max_matches: int = 80,
    ) -> str:
        session_dir = getattr(getattr(ctx, "session", None), "dir", None)
        if session_dir is None:
            return "ERROR: No active session directory for saved tool outputs."
        out_dir = (Path(session_dir) / "tool-outputs").resolve()
        if not name or not str(name).strip():
            if not out_dir.is_dir():
                return "No saved tool outputs in this session."
            files = sorted(out_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not files:
                return "No saved tool outputs in this session."
            lines = [f"- {p.name} ({p.stat().st_size:,} bytes)" for p in files[:30]]
            return "Saved tool outputs:\n" + "\n".join(lines)

        clean = str(name).strip().replace("\\", "/")
        if clean.startswith("tool-outputs/"):
            clean = clean[len("tool-outputs/"):]
        if "/" in clean or ".." in clean or not clean:
            return f"ERROR: Invalid tool output filename '{name}'."
        target = (out_dir / clean).resolve()
        if not target.is_relative_to(out_dir) or not target.is_file():
            return f"ERROR: Saved tool output '{clean}' not found."

        text = target.read_text(encoding="utf-8", errors="replace")
        all_lines = text.splitlines()
        total = len(all_lines)

        if query and str(query).strip():
            q = str(query).strip()
            try:
                pattern = re.compile(q, re.IGNORECASE)
            except re.error:
                pattern = re.compile(re.escape(q), re.IGNORECASE)
            cap = max(1, min(int(max_matches or 80), 300))
            hits: list[str] = []
            for idx, line in enumerate(all_lines, 1):
                if pattern.search(line):
                    hits.append(f"{idx}: {line[:400]}")
                    if len(hits) >= cap:
                        break
            if not hits:
                return f"No matches for {q!r} in {clean} ({total:,} lines)."
            return f"Matches in {clean} ({len(hits)} shown, {total:,} total lines):\n" + "\n".join(hits)

        s = max(1, int(start_line or 1))
        e = max(s, min(int(end_line or (s + 199)), s + 500, total))
        sliced = "\n".join(f"{i}: {all_lines[i - 1]}" for i in range(s, e + 1)) if total else ""
        return f"[{clean}: lines {s}-{e} of {total:,}]\n{truncate(sliced, 18_000, clean)}"


def register_script_tools(registry) -> None:
    registry.register(RunToolScriptTool())
    registry.register(ReadToolOutputTool())
