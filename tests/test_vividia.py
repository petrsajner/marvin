"""Unit tests for the dedicated local Vividia / Vividia Pro integration."""
from __future__ import annotations

import base64
import copy
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from harness import vividia
from harness.agent import build_registry
from harness.application import ApplicationService
from harness.config import Config, DEFAULTS, load_config
from harness.safety import Risk
from harness.tools.base import AgentContext
from harness.tools.vividia import VividiaActionTool, VividiaReadTool
from harness.web_api import create_app
from harness.work_modes import WORK_MODES

# Valid 1x1 PNG bytes for vision handoff tests.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

MOCK_TOOLS = [
    {
        "name": "vividia_status",
        "description": "Which program this is and whether it runs. More details follow.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "media_look",
        "description": "See a record as an image. Returns metadata and image content.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "generate",
        "description": "Generate images, video, or audio. Spends cloud credits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "section": {"type": "string"},
                "prompt": {"type": "string"},
            },
            "required": ["section", "prompt"],
        },
    },
    {
        "name": "library_folders",
        "description": "Manage production folder trees. List is read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {"action": {"type": "string"}},
        },
    },
    {
        "name": "paint_state",
        "description": "Inspect Paint Studio canvas and layers.",
        "inputSchema": {
            "type": "object",
            "properties": {"look": {"type": "boolean"}},
        },
    },
    {
        "name": "slow_read",
        "description": "Simulated slow read tool.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class _MockVividiaBridge:
    """Minimal loopback HTTP mock matching Vividia's /health, /automation/status, and /mcp."""

    def __init__(self, product_id: str = "vividia-pro", instance_id: str = "inst-1"):
        self.product_id = product_id
        self.instance_id = instance_id
        self.sessions: set[str] = set()
        self.next_session = 1
        self.calls: list[dict] = []
        self.expire_next_session = False
        self.disk_image: Path | None = None
        self.slow_event = threading.Event()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.slow_event.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3.0)

    def _make_handler(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                pass

            def _send_json(self, code: int, payload: dict, headers: dict[str, str] | None = None) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except OSError:
                    pass

            def do_GET(self):
                if self.path == "/health":
                    self._send_json(
                        200,
                        {
                            "service": vividia.BRIDGE_SERVICE,
                            "productId": bridge.product_id,
                            "instanceId": bridge.instance_id,
                        },
                    )
                    return
                if self.path == "/automation/status":
                    self._send_json(200, {"window": True})
                    return
                self._send_json(404, {"error": "not found"})

            def do_POST(self):
                if self.path != "/mcp":
                    self._send_json(404, {"error": "not found"})
                    return
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                method = body.get("method")
                rid = body.get("id")
                sid = self.headers.get("Mcp-Session-Id") or ""

                if method == "initialize":
                    new_sid = f"sid-{bridge.next_session}"
                    bridge.next_session += 1
                    bridge.sessions.add(new_sid)
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": rid,
                            "result": {
                                "protocolVersion": vividia.PROTOCOL_VERSION,
                                "capabilities": {"tools": {"listChanged": False}},
                                "serverInfo": {"name": bridge.product_id, "version": "0.17.69"},
                                "instructions": "Read vividia_guide first.",
                            },
                        },
                        headers={"Mcp-Session-Id": new_sid},
                    )
                    return

                if method == "notifications/initialized":
                    self.send_response(202)
                    if sid:
                        self.send_header("Mcp-Session-Id", sid)
                    self.end_headers()
                    return

                if bridge.expire_next_session:
                    bridge.expire_next_session = False
                    bridge.sessions.discard(sid)
                    self._send_json(
                        404,
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32001, "message": "Session not found; please re-initialize."},
                        },
                    )
                    return

                if sid and sid not in bridge.sessions:
                    self._send_json(
                        404,
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32001, "message": "Session not found; please re-initialize."},
                        },
                    )
                    return

                if method == "tools/list":
                    self._send_json(
                        200,
                        {"jsonrpc": "2.0", "id": rid, "result": {"tools": MOCK_TOOLS}},
                        headers={"Mcp-Session-Id": sid} if sid else None,
                    )
                    return

                if method == "tools/call":
                    params = body.get("params") or {}
                    tool_name = params.get("name")
                    arguments = params.get("arguments") or {}
                    bridge.calls.append({"name": tool_name, "arguments": arguments, "sid": sid})
                    if tool_name == "vividia_status":
                        self._send_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "result": {
                                    "content": [
                                        {"type": "text", "text": json.dumps({"program": "Vividia Pro", "ok": True})}
                                    ]
                                },
                            },
                        )
                        return
                    if tool_name == "media_look":
                        if arguments.get("use_disk") and bridge.disk_image:
                            self._send_json(
                                200,
                                {
                                    "jsonrpc": "2.0",
                                    "id": rid,
                                    "result": {
                                        "content": [
                                            {"type": "text", "text": json.dumps({"id": arguments.get("id"), "file": str(bridge.disk_image)})},
                                            {"type": "image", "data": base64.b64encode(TINY_PNG).decode("ascii"), "mimeType": "image/png"},
                                        ]
                                    },
                                },
                            )
                        else:
                            self._send_json(
                                200,
                                {
                                    "jsonrpc": "2.0",
                                    "id": rid,
                                    "result": {
                                        "content": [
                                            {"type": "text", "text": json.dumps({"id": arguments.get("id"), "kind": "picture"})},
                                            {"type": "image", "data": base64.b64encode(TINY_PNG).decode("ascii"), "mimeType": "image/png"},
                                        ]
                                    },
                                },
                            )
                        return
                    if tool_name == "generate":
                        self._send_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "result": {
                                    "content": [
                                        {"type": "text", "text": json.dumps({"runId": "run-123", "prompt": arguments.get("prompt")})}
                                    ]
                                },
                            },
                        )
                        return
                    if tool_name == "library_folders":
                        self._send_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "result": {
                                    "content": [
                                        {"type": "text", "text": json.dumps({"folders": ["EP01"]})}
                                    ]
                                },
                            },
                        )
                        return
                    if tool_name == "paint_state" and arguments.get("slow"):
                        bridge.slow_event.wait(timeout=10.0)
                        self._send_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": rid,
                                "result": {"content": [{"type": "text", "text": "{}"}]},
                            },
                        )
                        return
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": rid,
                            "result": {
                                "content": [{"type": "text", "text": f"Unknown tool {tool_name}"}],
                                "isError": True,
                            },
                        },
                    )
                    return

                self._send_json(200, {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}})

        return Handler


class VividiaTests(unittest.TestCase):
    def setUp(self):
        vividia.clear_sessions()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.local_appdata = self.root / "localappdata"
        self.local_appdata.mkdir()
        self.workspace = self.root / "project"
        self.workspace.mkdir()
        self.session_dir = self.root / "session"
        self.session_dir.mkdir()
        self.cfg = Config(copy.deepcopy(load_config().data), self.root)
        self.cfg.data["paths"]["runtime_dir"] = str(self.root / "runtime")
        self.env_patch = patch.dict(os.environ, {"LOCALAPPDATA": str(self.local_appdata)})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(vividia.clear_sessions)

    def _write_bridge_file(self, product: str, port: int, instance_id: str = "inst-1") -> Path:
        root = self.local_appdata / vividia.PRODUCTS[product]["data_dir_name"]
        root.mkdir(parents=True, exist_ok=True)
        path = root / "bridge.json"
        path.write_text(
            json.dumps({
                "service": vividia.BRIDGE_SERVICE,
                "port": port,
                "productId": product,
                "instanceId": instance_id,
            }),
            encoding="utf-8",
        )
        return path

    def _context(self, abort_flag: threading.Event | None = None) -> AgentContext:
        return AgentContext(
            cfg=self.cfg,
            session=SimpleNamespace(dir=self.session_dir),
            workspace=self.workspace,
            project_workspace=self.workspace,
            abort_flag=abort_flag,
        )

    def test_defaults_off_and_registry_gating(self):
        self.assertIn("vividia", DEFAULTS)
        self.assertEqual(DEFAULTS["vividia"], {"enabled": False, "product": "auto", "auto_start": True})
        self.assertFalse(vividia.enabled(self.cfg))
        for mode in WORK_MODES:
            self.assertNotIn("vividia_read", build_registry("agent", mode, self.cfg).names())
            self.assertNotIn("vividia_action", build_registry("agent", mode, self.cfg).names())
            self.assertNotIn("vividia_read", build_registry("agent", mode, None).names())
            self.assertNotIn("vividia_action", build_registry("agent", mode, None).names())

        self.cfg.data["vividia"]["enabled"] = True
        for mode in WORK_MODES:
            names = build_registry("agent", mode, self.cfg).names()
            self.assertIn("vividia_read", names)
            self.assertIn("vividia_action", names)

    def test_tool_schemas_are_static_and_risk_separated(self):
        read_tool = VividiaReadTool()
        action_tool = VividiaActionTool()
        self.assertEqual(read_tool.risk, Risk.SAFE)
        self.assertEqual(action_tool.risk, Risk.WRITE)
        self.assertEqual(read_tool.schema(), read_tool.schema())
        self.assertEqual(action_tool.schema(), action_tool.schema())

    def test_read_only_classification(self):
        for name in ("vividia_guide", "vividia_status", "library_list", "media_look", "paint_state", "models_list"):
            self.assertTrue(vividia.is_read_only_call(name), name)
        self.assertTrue(vividia.is_read_only_call("generate", {"section": "image", "model": "nb21", "dryRun": True}))
        self.assertTrue(vividia.is_read_only_call("library_folders", {"action": "list"}))
        self.assertTrue(vividia.is_read_only_call("library_folders", {}))
        self.assertTrue(vividia.is_read_only_call("image_tools", {"action": "list_tools"}))
        self.assertTrue(vividia.is_read_only_call("image_inpaint", {"action": "list_models"}))
        self.assertTrue(vividia.is_read_only_call("image_outpaint", {"action": "list_models"}))
        self.assertTrue(vividia.is_read_only_call("image_upscale", {"action": "list_models"}))
        self.assertTrue(vividia.is_read_only_call("image_relight", {"action": "list_spheres"}))
        self.assertTrue(vividia.is_read_only_call("mask_studio", {"action": "state"}))
        self.assertTrue(vividia.is_read_only_call("mesh3d_generate", {"action": "list_modes"}))

        for name, args in (
            ("generate", {"section": "image", "prompt": "cat"}),
            ("generate", {"section": "image", "prompt": "cat", "dryRun": False}),
            ("generate", {"section": "image", "prompt": "cat", "dryRun": "true"}),
            ("library_trash", {"ids": ["1"]}),
            ("library_folders", {"action": "remove"}),
            ("image_tools", {"action": "remove_bg"}),
            ("image_inpaint", {"action": "run"}),
            ("image_outpaint", {"action": "run"}),
            ("image_upscale", {"action": "run"}),
            ("image_relight", {"action": "relight"}),
            ("image_relight", {"action": "create_sphere"}),
            ("mask_studio", {"action": "generate"}),
            ("mesh3d_generate", {"action": "run"}),
            ("some_future_unknown_tool", {}),
        ):
            self.assertFalse(vividia.is_read_only_call(name, args), (name, args))

    def test_discovery_rejects_mismatched_product(self):
        mock = _MockVividiaBridge(product_id="vividia", instance_id="wrong-inst")
        mock.start()
        self.addCleanup(mock.stop)
        self._write_bridge_file("vividia-pro", mock.port, instance_id="wrong-inst")
        with patch.object(vividia, "BRIDGE_PORTS", (mock.port,)):
            self.assertIsNone(vividia.find_bridge("vividia-pro"))
            found = vividia.find_bridge("vividia")
            self.assertIsNotNone(found)
            self.assertEqual(found["port"], mock.port)

    def test_handshake_discovery_schema_lookup_and_session_recovery(self):
        mock = _MockVividiaBridge(product_id="vividia-pro", instance_id="inst-42")
        mock.start()
        self.addCleanup(mock.stop)
        self._write_bridge_file("vividia-pro", mock.port, instance_id="inst-42")
        self.cfg.data["vividia"]["enabled"] = True
        ctx = self._context()
        read_tool = VividiaReadTool()

        with patch.object(vividia, "BRIDGE_PORTS", (mock.port,)):
            listed = read_tool.run(ctx, tool="list_tools", arguments={"query": "gen"})
            self.assertIn("generate [action]", listed)
            self.assertNotIn("vividia_status", listed)

            schema_out = read_tool.run(ctx, tool="tool_schema", arguments={"name": "generate"})
            self.assertIn("Call via: vividia_action", schema_out)
            self.assertIn('"prompt"', schema_out)

            # Force server to expire session (HTTP 404 / -32001) and verify transparent recovery.
            mock.expire_next_session = True
            status_out = read_tool.run(ctx, tool="vividia_status")
            self.assertIn("Vividia Pro", status_out)
            self.assertEqual(mock.calls[-1]["name"], "vividia_status")
            self.assertEqual(mock.calls[-1]["sid"], "sid-2")

    def test_read_rejects_mutating_and_action_executes_mutating(self):
        mock = _MockVividiaBridge(product_id="vividia-pro", instance_id="inst-9")
        mock.start()
        self.addCleanup(mock.stop)
        self._write_bridge_file("vividia-pro", mock.port, instance_id="inst-9")
        self.cfg.data["vividia"]["enabled"] = True
        ctx = self._context()

        with patch.object(vividia, "BRIDGE_PORTS", (mock.port,)):
            denied = VividiaReadTool().run(ctx, tool="generate", arguments={"section": "image", "prompt": "x"})
            self.assertTrue(denied.startswith("ERROR:"))
            self.assertIn("vividia_action", denied)
            self.assertEqual(mock.calls, [])

            allowed_dry = VividiaReadTool().run(
                ctx, tool="generate", arguments={"section": "image", "prompt": "x", "dryRun": True}
            )
            self.assertIn("run-123", allowed_dry)
            self.assertEqual(mock.calls[-1]["name"], "generate")
            self.assertIs(mock.calls[-1]["arguments"].get("dryRun"), True)

            denied_dry_false = VividiaReadTool().run(
                ctx, tool="generate", arguments={"section": "image", "prompt": "x", "dryRun": False}
            )
            self.assertTrue(denied_dry_false.startswith("ERROR:"))
            self.assertIn("vividia_action", denied_dry_false)

            allowed_sub = VividiaReadTool().run(ctx, tool="library_folders", arguments={"action": "list"})
            self.assertIn("EP01", allowed_sub)

            denied_sub = VividiaReadTool().run(ctx, tool="library_folders", arguments={"action": "remove"})
            self.assertTrue(denied_sub.startswith("ERROR:"))

            meta_in_action = VividiaActionTool().run(ctx, tool="list_tools")
            self.assertTrue(meta_in_action.startswith("ERROR:"))
            self.assertIn("vividia_read", meta_in_action)

            ran = VividiaActionTool().run(
                ctx, tool="generate", arguments={"section": "image", "prompt": "a lighthouse"}
            )
            self.assertIn("run-123", ran)
            self.assertEqual(mock.calls[-1]["name"], "generate")

    def test_disabled_tools_refuse(self):
        ctx = self._context()
        self.cfg.data["vividia"]["enabled"] = False
        self.assertTrue(VividiaReadTool().run(ctx, tool="vividia_status").startswith("ERROR:"))
        self.assertTrue(VividiaActionTool().run(ctx, tool="generate", arguments={}).startswith("ERROR:"))

    def test_vision_handoff_saves_base64_and_prefers_disk_file(self):
        mock = _MockVividiaBridge(product_id="vividia-pro", instance_id="inst-img")
        disk_img = self.root / "existing.png"
        disk_img.write_bytes(TINY_PNG)
        mock.disk_image = disk_img
        mock.start()
        self.addCleanup(mock.stop)
        self._write_bridge_file("vividia-pro", mock.port, instance_id="inst-img")
        self.cfg.data["vividia"]["enabled"] = True

        with patch.object(vividia, "BRIDGE_PORTS", (mock.port,)):
            ctx1 = self._context()
            out1 = VividiaReadTool().run(ctx1, tool="media_look", arguments={"id": "img-1"})
            self.assertIn("Visual image attached", out1)
            self.assertIn("Do not call view_image", out1)
            self.assertEqual(len(ctx1.pending_images), 1)
            self.assertTrue(ctx1.pending_images[0].is_file())
            self.assertEqual(ctx1.pending_images[0].read_bytes(), TINY_PNG)

            ctx2 = self._context()
            out2 = VividiaReadTool().run(ctx2, tool="media_look", arguments={"id": "img-2", "use_disk": True})
            self.assertIn("existing.png", out2)
            self.assertEqual(ctx2.pending_images, [disk_img])

    def test_abort_flag_cancels_slow_request_promptly(self):
        mock = _MockVividiaBridge(product_id="vividia-pro", instance_id="inst-slow")
        mock.start()
        self.addCleanup(mock.stop)
        self._write_bridge_file("vividia-pro", mock.port, instance_id="inst-slow")
        self.cfg.data["vividia"]["enabled"] = True

        abort = threading.Event()
        ctx = self._context(abort_flag=abort)
        timer = threading.Timer(0.3, abort.set)
        timer.start()
        self.addCleanup(timer.cancel)

        start = time.monotonic()
        with patch.object(vividia, "BRIDGE_PORTS", (mock.port,)):
            out = VividiaReadTool().run(ctx, tool="paint_state", arguments={"slow": True})
        elapsed = time.monotonic() - start
        self.assertTrue(out.startswith("ERROR:"))
        self.assertIn("Cancelled", out)
        self.assertLess(elapsed, 3.0)

    def test_web_api_settings_persistence_and_config_for(self):
        with patch.object(vividia, "status", return_value={
            "enabled": False,
            "product": "auto",
            "auto_start": True,
            "apps": [],
        }) as status_mock:
            service = ApplicationService(self.cfg, llm_factory=lambda c: None, manage_model=False)
            self.addCleanup(lambda: (service.close(), service.models.wait(3)))
            app = create_app(self.cfg, service=service)
            client = TestClient(app)

            res_get = client.get("/api/vividia")
            self.assertEqual(res_get.status_code, 200)
            self.assertFalse(res_get.json()["enabled"])

            status_mock.side_effect = lambda cfg: {
                "enabled": vividia.enabled(cfg),
                "product": vividia.configured_product(cfg),
                "auto_start": vividia.auto_start_enabled(cfg),
                "apps": [],
            }
            res_post = client.post(
                "/api/vividia",
                json={"enabled": True, "product": "vividia", "auto_start": False},
            )
            self.assertEqual(res_post.status_code, 200)
            self.assertEqual(res_post.json()["enabled"], True)
            self.assertEqual(res_post.json()["product"], "vividia")
            self.assertEqual(res_post.json()["auto_start"], False)

            saved = json.loads(service.preferences_path.read_text(encoding="utf-8"))
            self.assertTrue(saved["vividia_enabled"])
            self.assertEqual(saved["vividia_product"], "vividia")
            self.assertFalse(saved["vividia_auto_start"])

            run_cfg = service.config_for(service.new_session(work_mode="discussion"))
            self.assertTrue(vividia.enabled(run_cfg))
            self.assertEqual(vividia.configured_product(run_cfg), "vividia")
            self.assertFalse(vividia.auto_start_enabled(run_cfg))

            bad = client.post("/api/vividia", json={"product": "invalid"})
            self.assertEqual(bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
