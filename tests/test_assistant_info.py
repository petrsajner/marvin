"""Tests for the description of the running model that other local programs read."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from harness import infernix_backend
from harness.application import ApplicationService
from harness.assistant_info import thinking_levels
from harness.config import Config, load_config
from harness.model_switch import ModelSwitchSnapshot
from harness.web_api import create_app


class AssistantInfoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        data = copy.deepcopy(load_config().data)
        data["agent"]["workspace"] = None
        self.cfg = Config(data, Path(self.temp.name))
        self.service = ApplicationService(self.cfg, manage_model=False)
        self.client = TestClient(create_app(self.cfg, service=self.service))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def ask(self, state="running", model="mistral5_infernix", processing=False, switch=None):
        with patch("harness.servermgmt.server_state", return_value=state), \
             patch("harness.servermgmt.running_model", return_value=model), \
             patch("harness.servermgmt.slots_processing", return_value=processing), \
             patch.object(self.service.models, "snapshot", return_value=switch or ModelSwitchSnapshot()):
            response = self.client.get("/api/assistant")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def levels(self, key):
        self.cfg.data["default_model"] = key
        return thinking_levels(self.cfg)

    def test_running_model_is_described_with_ready_request_fields(self):
        run = self.cfg.path("paths.runtime_dir") / "model-run.json"
        run.write_text(json.dumps({"model": "mistral5_infernix", "context": 131072}))
        info = self.ask()
        self.assertEqual((info["status"], info["busy"], info["error"]), ("ready", False, ""))
        self.assertEqual(info["base_url"], "http://127.0.0.1:8080/v1")
        model = info["model"]
        self.assertTrue(model["vision"] and model["tools"])
        self.assertEqual(model["context"], 131072)
        self.assertEqual(list(model["thinking"]), ["max", "high", "low"])
        self.assertEqual(model["thinking"]["low"]["reasoning_effort"], "low")
        self.assertNotIn("top_k", model["thinking"]["low"])
        self.assertTrue(self.ask(processing=True)["busy"])
        self.assertTrue(self.ask(processing=None)["busy"])

    def test_every_model_offers_only_the_levels_it_accepts(self):
        q5 = self.levels("q5")
        self.assertEqual(list(q5), ["xhigh", "medium", "low", "off"])
        self.assertEqual(q5["low"]["chat_template_kwargs"], {"reasoning_effort": "low"})
        self.assertEqual(q5["off"]["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(q5["off"]["presence_penalty"], 1.5)
        self.assertEqual(list(self.levels("qwen4_q5")), ["xhigh", "high", "low", "off"])
        for key in self.cfg.data["models"]:
            for name, fields in self.levels(key).items():
                chosen = fields.get("reasoning_effort") or fields["chat_template_kwargs"].get("reasoning_effort")
                self.assertEqual(chosen, None if name == "off" else name, (key, name))

    def test_states_without_a_model(self):
        self.assertEqual(self.ask("down", None)["status"], "off")
        self.assertEqual(self.ask("starting")["status"], "loading")
        self.assertEqual(self.ask("running", switch=ModelSwitchSnapshot("starting", "q5"))["status"], "loading")
        failed = self.ask("down", None, switch=ModelSwitchSnapshot("failed", "q5", "Not enough memory."))
        self.assertEqual((failed["status"], failed["error"], failed["model"]), ("failed", "Not enough memory.", None))

    def test_waiting_request_outlasts_a_long_answer_on_infernix(self):
        argv = infernix_backend.server_argv(self.cfg, "mistral5_infernix", 262144)
        self.assertEqual(argv[argv.index("--pending-timeout-ms") + 1], "3600000")


if __name__ == "__main__":
    unittest.main()
