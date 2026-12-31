"""Local Vividia / Vividia Pro studio integration over its loopback bridge.

This is a dedicated, first-party client mirroring ``harness/openart.py`` rather
than a general MCP host or plugin framework. It speaks directly to the
Streamable HTTP ``/mcp`` endpoint hosted inside the running Vividia or Vividia
Pro bridge (``bridge.json`` + ``/health`` verification), so there are zero
extra background MCP processes and no binary locks during Vividia updates.

Two safety rules govern every call:
- Off by default, and off means off even when Vividia is running.
- Never retry a mutating or paid call after a mid-request disconnect so a cloud
  render cannot be submitted twice. Only expired sessions (HTTP 404 / -32001,
  rejected before execution) and read-only calls retry once.
"""
from __future__ import annotations

import base64
import concurrent.futures
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests

from harness.config import Config
from harness.i18n import t

BRIDGE_SERVICE = "vividia-bridge"
BRIDGE_PORTS = tuple(range(43720, 43730))
PRODUCTS: dict[str, dict[str, Any]] = {
    "vividia": {
        "name": "Vividia",
        "data_dir_name": "com.vividia.desktop",
        "preferred_port": 43720,
        "default_exe_rel": ("Vividia", "vividia.exe"),
    },
    "vividia-pro": {
        "name": "Vividia Pro",
        "data_dir_name": "com.vividia.pro",
        "preferred_port": 43721,
        "default_exe_rel": ("Vividia Pro", "vividia.exe"),
    },
}
VALID_PRODUCTS = ("auto", "vividia", "vividia-pro")
PROTOCOL_VERSION = "2025-06-18"

HEALTH_TIMEOUT = 0.8
READ_TIMEOUT = 120.0
ACTION_TIMEOUT = 900.0
START_BRIDGE_TIMEOUT = 120.0
START_WINDOW_TIMEOUT = 90.0
POLL_INTERVAL = 0.5
ABORT_POLL_INTERVAL = 0.25

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
DETACHED_PROCESS = 0x00000008 if os.name == "nt" else 0
CREATE_NEW_PROCESS_GROUP = 0x00000200 if os.name == "nt" else 0

READ_ONLY_TOOLS = frozenset({
    "vividia_guide",
    "vividia_status",
    "knowledge_list",
    "knowledge_get",
    "project_list",
    "library_list",
    "library_get",
    "media_look",
    "styles_list",
    "voices_list",
    "models_list",
    "panel_controls",
    "model_guide",
    "queue_jobs",
    "transcript",
    "paint_state",
    "recipe_list",
    "recipe_runs",
    "recipe_state",
    "starlight_browse",
})

READ_ONLY_SUBACTIONS: dict[str, frozenset[str]] = {
    "library_folders": frozenset({"", "list"}),
    "image_tools": frozenset({"list_tools"}),
    "image_inpaint": frozenset({"list_models"}),
    "image_outpaint": frozenset({"list_models"}),
    "image_upscale": frozenset({"list_models"}),
    "image_relight": frozenset({"list_spheres"}),
    "mask_studio": frozenset({"", "state"}),
    "mesh3d_generate": frozenset({"list_modes"}),
}

NO_WINDOW_REQUIRED_TOOLS = frozenset({
    "vividia_guide",
    "knowledge_list",
    "knowledge_get",
    "knowledge_note",
    "vividia_status",
})

_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_MIME_TO_SUFFIX = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}
_SAFE_STEM_RE = re.compile(r"[^a-zA-Z0-9._-]+")

_SESSION_LOCK = threading.Lock()
_SESSIONS: dict[tuple[str, str, str], dict[str, Any]] = {}


class VividiaError(RuntimeError):
    """Error talking to or launching Vividia / Vividia Pro."""


class VividiaAborted(VividiaError):
    """Raised when the user stops the active run while waiting on Vividia."""


# ------------------------------------------------------------------ safety classification
def is_read_only_call(tool_name: str, arguments: dict[str, Any] | None = None) -> bool:
    """Return True only when the call is strictly read-only and free."""
    name = str(tool_name or "").strip()
    if name in READ_ONLY_TOOLS:
        return True
    args = arguments if isinstance(arguments, dict) else {}
    if name == "generate":
        return args.get("dryRun") is True
    allowed_actions = READ_ONLY_SUBACTIONS.get(name)
    if allowed_actions is not None:
        action = str(args.get("action") or "").strip().lower()
        return action in allowed_actions
    return False


# ------------------------------------------------------------------ config helpers
def enabled(cfg: Config | None) -> bool:
    """The owner's switch. Off by default, and off means off even when running."""
    if cfg is None:
        return False
    try:
        return bool(cfg.data.get("vividia", {}).get("enabled"))
    except AttributeError:
        return False


def configured_product(cfg: Config | None) -> str:
    if cfg is None:
        return "auto"
    raw = str((cfg.data.get("vividia") or {}).get("product") or "auto").strip().lower()
    return raw if raw in VALID_PRODUCTS else "auto"


def auto_start_enabled(cfg: Config | None) -> bool:
    if cfg is None:
        return True
    section = cfg.data.get("vividia") or {}
    return section.get("auto_start", True) is not False


def _local_app_data() -> Path:
    env = os.environ.get("LOCALAPPDATA")
    if env:
        return Path(env)
    return Path.home() / "AppData" / "Local"


def data_root(product: str) -> Path:
    spec = PRODUCTS[product]
    return _local_app_data() / spec["data_dir_name"]


def _normalize_path(value: str | Path) -> str:
    try:
        return os.path.normcase(os.path.normpath(str(value)))
    except (TypeError, ValueError):
        return ""


def app_info(product: str) -> dict[str, Any]:
    """Read local installation metadata for Vividia or Vividia Pro without launching it."""
    spec = PRODUCTS[product]
    root = data_root(product)
    version = ""
    exe_candidate = ""
    meta_file = root / "vividia-app.json"
    if meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(meta, dict):
                version = str(meta.get("version") or "").strip()
                exe_candidate = str(meta.get("exe") or "").strip()
        except (OSError, ValueError):
            pass
    default_exe = _local_app_data().joinpath(*spec["default_exe_rel"])
    exe_path = ""
    if exe_candidate and Path(exe_candidate).is_file():
        exe_path = exe_candidate
    elif default_exe.is_file():
        exe_path = str(default_exe)
    elif exe_candidate:
        exe_path = exe_candidate
    return {
        "id": product,
        "name": spec["name"],
        "installed": bool(exe_path and Path(exe_path).is_file()),
        "version": version,
        "exe": exe_path,
        "data_root": str(root),
    }


# ------------------------------------------------------------------ discovery & status
def bridge_ports_for_product(product: str) -> list[int]:
    preferred = int(PRODUCTS[product]["preferred_port"])
    return [preferred, *(port for port in BRIDGE_PORTS if port != preferred)]


def _probe_health(port: int, *, timeout: float = HEALTH_TIMEOUT) -> dict[str, Any] | None:
    try:
        resp = requests.get(f"http://127.0.0.1:{port}/health", timeout=(min(0.4, timeout), timeout))
        if resp.status_code != 200:
            return None
        body = resp.json()
        if isinstance(body, dict) and body.get("service") == BRIDGE_SERVICE:
            return body
    except (requests.RequestException, ValueError):
        return None
    return None


def _scan_ports(ports: list[int] | tuple[int, ...]) -> dict[int, dict[str, Any]]:
    """Probe loopback bridge ports concurrently so closed Windows ports do not stall UI."""
    unique = list(dict.fromkeys(ports))
    if not unique:
        return {}
    if len(unique) == 1:
        health = _probe_health(unique[0])
        return {unique[0]: health} if health else {}
    found: dict[int, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(unique)) as pool:
        futures = {pool.submit(_probe_health, port): port for port in unique}
        for future, port in futures.items():
            try:
                health = future.result()
            except Exception:  # noqa: BLE001
                health = None
            if health:
                found[port] = health
    return found


def _probe_window(base_url: str, *, timeout: float = HEALTH_TIMEOUT) -> bool:
    try:
        resp = requests.get(f"{base_url}/automation/status", timeout=(min(0.4, timeout), timeout))
        if resp.status_code != 200:
            return False
        body = resp.json()
        return isinstance(body, dict) and bool(body.get("window"))
    except (requests.RequestException, ValueError):
        return False


def _bridge_matches(product: str, health: dict[str, Any], *, expected_instance: str = "") -> bool:
    reported_product = str(health.get("productId") or "").strip()
    reported_instance = str(health.get("instanceId") or "").strip()
    if expected_instance and reported_instance and reported_instance != expected_instance:
        return False
    if reported_product:
        return reported_product == product
    reported_root = str(health.get("dataRoot") or "").strip()
    if reported_root:
        return _normalize_path(reported_root) == _normalize_path(data_root(product))
    return False


def _bridge_record(product: str, port: int, health: dict[str, Any]) -> dict[str, Any]:
    return {
        "product": product,
        "port": port,
        "base_url": f"http://127.0.0.1:{port}",
        "instance_id": str(health.get("instanceId") or ""),
        "health": health,
    }


def find_bridge(product: str, *, _scanned: dict[int, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Locate the running loopback bridge for `product`, or return None."""
    if product not in PRODUCTS:
        raise VividiaError(t("Unknown Vividia product: {product}", product=product))
    root = data_root(product)
    bridge_file = root / "bridge.json"
    if bridge_file.is_file():
        try:
            facts = json.loads(bridge_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            facts = None
        if isinstance(facts, dict):
            port = facts.get("port")
            instance_id = str(facts.get("instanceId") or "").strip()
            reported_product = str(facts.get("productId") or "").strip()
            if (isinstance(port, int) and 0 < port < 65536
                    and (not reported_product or reported_product == product)):
                health = _scanned.get(port) if _scanned is not None else _probe_health(port)
                if health and _bridge_matches(product, health, expected_instance=instance_id):
                    return _bridge_record(product, port, health)
    scanned = _scanned if _scanned is not None else _scan_ports(bridge_ports_for_product(product))
    for port in bridge_ports_for_product(product):
        health = scanned.get(port)
        if health and _bridge_matches(product, health):
            return _bridge_record(product, port, health)
    return None


def status(cfg: Config | None) -> dict[str, Any]:
    """Report config and live installed/running state without launching anything."""
    scanned = _scan_ports(BRIDGE_PORTS)
    apps = []
    for product in ("vividia-pro", "vividia"):
        info = app_info(product)
        bridge = find_bridge(product, _scanned=scanned)
        window_ready = _probe_window(bridge["base_url"]) if bridge else False
        apps.append({
            **info,
            "running": bridge is not None,
            "window": window_ready,
            "port": bridge["port"] if bridge else None,
        })
    return {
        "enabled": enabled(cfg),
        "product": configured_product(cfg),
        "auto_start": auto_start_enabled(cfg),
        "apps": apps,
    }


def resolve_product(cfg: Config | None, requested: str = "") -> str:
    """Resolve target product from explicit argument, setting, or running/installed state."""
    req = str(requested or "").strip().lower()
    if req in PRODUCTS:
        return req
    pref = configured_product(cfg)
    if pref in PRODUCTS:
        return pref
    running = [p for p in ("vividia-pro", "vividia") if find_bridge(p) is not None]
    if running:
        return running[0]
    installed = [p for p in ("vividia-pro", "vividia") if app_info(p)["installed"]]
    if installed:
        return installed[0]
    return "vividia-pro"


# ------------------------------------------------------------------ auto-start
def _check_abort(abort_flag: Any) -> None:
    if abort_flag is not None and abort_flag.is_set():
        raise VividiaAborted(t("Cancelled while waiting for Vividia."))


def _sleep_abortable(seconds: float, abort_flag: Any) -> None:
    deadline = time.monotonic() + seconds
    while True:
        _check_abort(abort_flag)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(ABORT_POLL_INTERVAL, remaining))


def ensure_bridge(
    cfg: Config | None,
    product: str,
    *,
    require_window: bool = True,
    abort_flag: Any = None,
) -> dict[str, Any]:
    """Return a live bridge record, optionally launching the desktop app if closed."""
    name = PRODUCTS[product]["name"]
    bridge = find_bridge(product)
    if bridge is None:
        if not auto_start_enabled(cfg):
            raise VividiaError(
                t("{name} is not running. Open {name} or enable auto-start in Settings.", name=name)
            )
        info = app_info(product)
        exe = info.get("exe") or ""
        if not info.get("installed") or not exe:
            raise VividiaError(t("{name} is not installed on this computer.", name=name))
        flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | NO_WINDOW
        try:
            subprocess.Popen(
                [exe],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )
        except OSError as exc:
            raise VividiaError(f"{name}: {type(exc).__name__}: {exc}") from exc
        deadline = time.monotonic() + START_BRIDGE_TIMEOUT
        while time.monotonic() < deadline:
            _sleep_abortable(POLL_INTERVAL, abort_flag)
            bridge = find_bridge(product)
            if bridge is not None:
                break
        if bridge is None:
            raise VividiaError(
                t("{name} was started, but its bridge did not answer within 2 minutes.", name=name)
            )
    if require_window and not _probe_window(bridge["base_url"]):
        deadline = time.monotonic() + START_WINDOW_TIMEOUT
        while time.monotonic() < deadline:
            _sleep_abortable(POLL_INTERVAL, abort_flag)
            if _probe_window(bridge["base_url"]):
                break
        else:
            raise VividiaError(
                t("{name} bridge is running, but its window is not ready.", name=name)
            )
    return bridge


# ------------------------------------------------------------------ HTTP MCP client
def _post_jsonrpc_abortable(
    url: str,
    payload: dict[str, Any],
    *,
    headers: dict[str, str],
    timeout: float,
    abort_flag: Any = None,
) -> tuple[int, dict[str, str], Any]:
    """Send a JSON-RPC POST request in a worker thread while polling `abort_flag`."""
    _check_abort(abort_flag)
    session = requests.Session()
    result_box: dict[str, Any] = {}
    done = threading.Event()

    def _worker() -> None:
        try:
            resp = session.post(
                url,
                json=payload,
                headers=headers,
                timeout=(10.0, timeout),
            )
            try:
                body = resp.json() if resp.content else None
            except ValueError:
                body = resp.text
            result_box["status"] = resp.status_code
            result_box["headers"] = {k.lower(): v for k, v in resp.headers.items()}
            result_box["body"] = body
        except BaseException as exc:  # noqa: BLE001
            result_box["error"] = exc
        finally:
            done.set()

    thread = threading.Thread(target=_worker, name="marvin-vividia-rpc", daemon=True)
    thread.start()
    while not done.wait(ABORT_POLL_INTERVAL):
        if abort_flag is not None and abort_flag.is_set():
            try:
                session.close()
            except Exception:  # noqa: BLE001
                pass
            raise VividiaAborted(t("Cancelled while waiting for Vividia."))
    try:
        session.close()
    except Exception:  # noqa: BLE001
        pass
    if "error" in result_box:
        err = result_box["error"]
        if isinstance(err, Exception):
            raise err
        raise VividiaError(str(err))
    return result_box["status"], result_box["headers"], result_box["body"]


def _session_key(bridge: dict[str, Any]) -> tuple[str, str, str]:
    return (bridge["product"], bridge["base_url"], bridge.get("instance_id") or "")


def _invalidate_session(key: tuple[str, str, str]) -> None:
    with _SESSION_LOCK:
        _SESSIONS.pop(key, None)


def clear_sessions() -> None:
    """Clear cached MCP sessions and tool catalogues (used by tests)."""
    with _SESSION_LOCK:
        _SESSIONS.clear()


def _ensure_session(bridge: dict[str, Any], *, abort_flag: Any = None) -> str:
    key = _session_key(bridge)
    with _SESSION_LOCK:
        existing = _SESSIONS.get(key)
        if existing and existing.get("session_id"):
            return str(existing["session_id"])
    url = f"{bridge['base_url']}/mcp"
    init_payload = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex,
        "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "marvin", "version": "1.0"},
        },
    }
    status_code, headers, body = _post_jsonrpc_abortable(
        url,
        init_payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=30.0,
        abort_flag=abort_flag,
    )
    if status_code != 200 or not isinstance(body, dict):
        raise VividiaError(
            t("Vividia bridge rejected initialization (HTTP {code}).", code=status_code)
        )
    if "error" in body and body["error"]:
        err = body["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise VividiaError(str(msg))
    session_id = headers.get("mcp-session-id", "")
    instructions = ""
    result = body.get("result")
    if isinstance(result, dict):
        instructions = str(result.get("instructions") or "")
    # Send initialized notification (best effort; server answers 202 with empty body).
    try:
        _post_jsonrpc_abortable(
            url,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers={
                "Content-Type": "application/json",
                **({"Mcp-Session-Id": session_id} if session_id else {}),
            },
            timeout=10.0,
            abort_flag=abort_flag,
        )
    except requests.RequestException:
        pass
    with _SESSION_LOCK:
        _SESSIONS[key] = {
            "session_id": session_id,
            "tools": None,
            "instructions": instructions,
        }
    return session_id


def _is_session_expired(status_code: int, body: Any) -> bool:
    if status_code == 404:
        return True
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and err.get("code") == -32001:
            return True
    return False


def _rpc(
    cfg: Config | None,
    product: str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: float,
    require_window: bool = True,
    retry_on_disconnect: bool = False,
    abort_flag: Any = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Send a JSON-RPC request to the Vividia bridge and return ``(bridge, result)``."""
    session_retried = False
    disconnect_retried = False
    while True:
        bridge = ensure_bridge(cfg, product, require_window=require_window, abort_flag=abort_flag)
        key = _session_key(bridge)
        session_id = _ensure_session(bridge, abort_flag=abort_flag)
        url = f"{bridge['base_url']}/mcp"
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": uuid.uuid4().hex,
            "method": method,
        }
        if params is not None:
            payload["params"] = params
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            **({"Mcp-Session-Id": session_id} if session_id else {}),
        }
        try:
            status_code, _resp_headers, body = _post_jsonrpc_abortable(
                url,
                payload,
                headers=headers,
                timeout=timeout,
                abort_flag=abort_flag,
            )
        except VividiaAborted:
            raise
        except requests.Timeout as exc:
            raise VividiaError(t("Vividia did not answer in time.")) from exc
        except requests.ConnectionError as exc:
            _invalidate_session(key)
            if retry_on_disconnect and not disconnect_retried:
                disconnect_retried = True
                continue
            raise VividiaError(
                t("Lost connection to {name}.", name=PRODUCTS[product]["name"])
            ) from exc
        except requests.RequestException as exc:
            raise VividiaError(f"{type(exc).__name__}: {exc}") from exc

        if _is_session_expired(status_code, body) and not session_retried:
            _invalidate_session(key)
            session_retried = True
            continue
        if status_code != 200 or not isinstance(body, dict):
            detail = ""
            if isinstance(body, dict):
                err = body.get("error")
                detail = err.get("message", "") if isinstance(err, dict) else str(err or "")
            elif isinstance(body, str):
                detail = body[:400]
            raise VividiaError(
                detail or t("Vividia bridge returned HTTP {code}.", code=status_code)
            )
        if body.get("error"):
            err = body["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise VividiaError(str(msg))
        result = body.get("result")
        if not isinstance(result, dict):
            raise VividiaError(t("Vividia returned an unexpected response."))
        return bridge, result


def list_tools(
    cfg: Config | None,
    *,
    product: str = "",
    refresh: bool = False,
    abort_flag: Any = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Return ``(resolved_product, tools_list)`` from live ``tools/list`` (cached per bridge)."""
    resolved = resolve_product(cfg, product)
    if not refresh:
        bridge = find_bridge(resolved)
        if bridge is not None:
            key = _session_key(bridge)
            with _SESSION_LOCK:
                cached = (_SESSIONS.get(key) or {}).get("tools")
            if isinstance(cached, list):
                return resolved, list(cached)
    bridge, result = _rpc(
        cfg,
        resolved,
        "tools/list",
        None,
        timeout=READ_TIMEOUT,
        require_window=False,
        retry_on_disconnect=True,
        abort_flag=abort_flag,
    )
    raw_tools = result.get("tools")
    tools = [item for item in raw_tools if isinstance(item, dict)] if isinstance(raw_tools, list) else []
    key = _session_key(bridge)
    with _SESSION_LOCK:
        entry = _SESSIONS.setdefault(key, {"session_id": "", "tools": None, "instructions": ""})
        entry["tools"] = tools
    return resolved, list(tools)


def _extract_file_from_text(text_chunk: str) -> Path | None:
    stripped = text_chunk.strip()
    if not stripped.startswith("{"):
        return None
    try:
        parsed = json.loads(stripped)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    candidate = str(parsed.get("file") or "").strip()
    if not candidate:
        return None
    path = Path(candidate)
    if path.is_file() and path.suffix.lower() in _IMAGE_SUFFIXES:
        return path
    return None


def _save_base64_image(data: str, mime_type: str, tool_name: str, image_dir: Path | None) -> Path | None:
    try:
        raw = base64.b64decode(data)
    except (ValueError, TypeError):
        return None
    if not raw:
        return None
    suffix = _MIME_TO_SUFFIX.get(mime_type.lower().split(";")[0].strip(), ".png")
    target_dir = image_dir or (Path(tempfile.gettempdir()) / "marvin-vividia")
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = _SAFE_STEM_RE.sub("_", tool_name).strip("_") or "vividia"
    path = target_dir / f"{stem}-{uuid.uuid4().hex[:8]}{suffix}"
    path.write_bytes(raw)
    return path


def call_tool(
    cfg: Config | None,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    product: str = "",
    read_only: bool = False,
    image_dir: Path | None = None,
    abort_flag: Any = None,
) -> dict[str, Any]:
    """Invoke a Vividia / Vividia Pro tool and collect text plus any returned images."""
    if not enabled(cfg):
        return {
            "ok": False,
            "product": "",
            "product_name": "",
            "text": "",
            "images": [],
            "error": t("Vividia integration is switched off in settings."),
        }
    resolved = resolve_product(cfg, product)
    clean_name = str(tool_name or "").strip()
    if not clean_name:
        return {
            "ok": False,
            "product": resolved,
            "product_name": PRODUCTS[resolved]["name"],
            "text": "",
            "images": [],
            "error": t("Missing Vividia tool name."),
        }
    timeout = READ_TIMEOUT if read_only else ACTION_TIMEOUT
    require_window = clean_name not in NO_WINDOW_REQUIRED_TOOLS
    # Never retry mutating/paid calls after a mid-request disconnect.
    retry_on_disconnect = read_only
    try:
        _bridge, result = _rpc(
            cfg,
            resolved,
            "tools/call",
            {"name": clean_name, "arguments": arguments if isinstance(arguments, dict) else {}},
            timeout=timeout,
            require_window=require_window,
            retry_on_disconnect=retry_on_disconnect,
            abort_flag=abort_flag,
        )
    except VividiaError as exc:
        return {
            "ok": False,
            "product": resolved,
            "product_name": PRODUCTS[resolved]["name"],
            "text": "",
            "images": [],
            "error": str(exc),
        }

    is_error = bool(result.get("isError"))
    content = result.get("content")
    text_parts: list[str] = []
    images: list[Path] = []
    seen_files: set[str] = set()
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            item_type = item.get("type")
            if item_type == "text":
                chunk = str(item.get("text") or "")
                text_parts.append(chunk)
                file_path = _extract_file_from_text(chunk)
                if file_path is not None:
                    norm = _normalize_path(file_path)
                    if norm not in seen_files:
                        seen_files.add(norm)
                        images.append(file_path)
            elif item_type == "image":
                if images:
                    # The JSON text block already gave us a valid image file on disk.
                    continue
                data = str(item.get("data") or "")
                mime_type = str(item.get("mimeType") or "image/png")
                saved = _save_base64_image(data, mime_type, clean_name, image_dir)
                if saved is not None:
                    norm = _normalize_path(saved)
                    if norm not in seen_files:
                        seen_files.add(norm)
                        images.append(saved)
    joined = "\n".join(part for part in text_parts if part)
    if not joined and not images:
        joined = json.dumps(result, ensure_ascii=False, indent=2)
    return {
        "ok": not is_error,
        "product": resolved,
        "product_name": PRODUCTS[resolved]["name"],
        "text": joined,
        "images": images,
        "error": joined if is_error else "",
    }
