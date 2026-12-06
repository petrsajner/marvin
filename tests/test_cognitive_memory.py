"""Unit tests for Marvin's built-in CPU-first associative cognitive memory."""
from __future__ import annotations

import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from harness import cognitive_memory as cm
from harness.cognitive_memory import CognitiveBrain, Episode, SECONDS_PER_DAY
from harness.config import Config, load_config


def _unit_vec(seed: int, dim: int = 64, base: np.ndarray | None = None, noise: float = 0.08) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if base is None:
        v = rng.normal(0.0, 1.0, size=dim).astype(np.float32)
    else:
        v = base + rng.normal(0.0, noise, size=dim).astype(np.float32)
    return (v / max(float(np.linalg.norm(v)), 1e-9)).astype(np.float32)


class CognitiveBrainTests(unittest.TestCase):
    def test_incremental_ingest_ltp_dedup_and_hub_relocation(self):
        brain = CognitiveBrain(dim=64, min_cos_gate=0.45, min_z_gate=1.5)
        now = time.time()
        topic = _unit_vec(1, 64)

        for k in range(4):
            ep = Episode(
                episode_id=f"s1#t{k:03d}",
                session_id="s1",
                turn_index=k,
                timestamp=now + k * 10,
                work_mode="development",
                workspace="arcade",
                session_title="Arcade",
                user_text=f"Build arcade pygame step {k} with neon sprites and audio mixer.",
                assistant_text=f"Implemented arcade pygame step {k} and verified audio output.",
                memory_saves=["Use 2D stereo array for pygame SoundBank"] if k in (1, 2) else [],
                valence_hint=0.75,
            )
            brain.ingest_turn(
                ep,
                ep_vec=_unit_vec(10 + k, 64, base=topic, noise=0.12),
                fact_vecs=[_unit_vec(100, 64, base=topic, noise=0.04)] if ep.memory_saves else None,
                auto_sleep_every=0,
            )

        facts = [n for n in brain.nodes if n.is_fact]
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0].reinforcements, 2)

        sleep = brain.consolidate(now_ts=now + 100)
        self.assertGreaterEqual(sleep["hubs_created"], 1)
        base_before = [n.node_id for n in brain.nodes[: brain._n_base]]

        # Inserting a turn after hubs exist relocates hubs cleanly without shifting base indices.
        ep_after = Episode(
            episode_id="s2#t000",
            session_id="s2",
            turn_index=0,
            timestamp=now + 200,
            work_mode="research",
            workspace="health",
            session_title="Research",
            user_text="Investigate vitamin B8 inositol signaling pathways.",
            assistant_text="Summary of vitamin B8 and cellular pathways completed.",
            valence_hint=0.60,
        )
        brain.ingest_turn(ep_after, ep_vec=_unit_vec(999, 64), auto_sleep_every=0)
        self.assertEqual([n.node_id for n in brain.nodes[: len(base_before)]], base_before)
        self.assertEqual(brain.nodes[brain._n_base - 1].node_id, "s2#t000")
        self.assertTrue(all(n.tier == "second_order" for n in brain.nodes[brain._n_base :]))

    def test_ebbinghaus_archives_only_trivial_old_stm(self):
        brain = CognitiveBrain(dim=64, archive_retention_threshold=0.20)
        t0 = 1_700_000_000.0
        trivial = Episode(
            episode_id="s1#t000", session_id="s1", turn_index=0, timestamp=t0,
            work_mode="discussion", workspace="", session_title="Chat",
            user_text="Check that small thing again.", assistant_text="Sure, checking.",
            valence_hint=0.20,
        )
        substantive = Episode(
            episode_id="s1#t001", session_id="s1", turn_index=1, timestamp=t0 + 10,
            work_mode="research", workspace="", session_title="Research",
            user_text="Analyze long-term metabolic pathways of vitamin B8 and inositol.",
            assistant_text=(
                "Vitamin B8 (myo-inositol) participates in cellular signaling, insulin sensitivity, "
                "and phospholipid synthesis across nervous tissue. Key clinical studies summarized."
            ),
            valence_hint=0.40,
        )
        durable = Episode(
            episode_id="s1#t002", session_id="s1", turn_index=2, timestamp=t0 + 20,
            work_mode="development", workspace="", session_title="Rule",
            user_text="Remember permanently: never push to GitHub without explicit approval.",
            assistant_text="Saved to memory.",
            memory_saves=["Always commit locally to main; never push without explicit request."],
            valence_hint=0.95,
        )
        brain.ingest_turn(trivial, ep_vec=_unit_vec(11, 64), auto_sleep_every=0)
        brain.ingest_turn(substantive, ep_vec=_unit_vec(22, 64), auto_sleep_every=0)
        brain.ingest_turn(durable, ep_vec=_unit_vec(33, 64), fact_vecs=[_unit_vec(34, 64)], auto_sleep_every=0)

        stats = brain.consolidate(now_ts=t0 + 400 * SECONDS_PER_DAY, apply_decay=True)
        self.assertEqual(stats["archived_stm"], 1)
        self.assertTrue(brain.nodes[brain.id_to_idx["s1#t000"]].archived)
        self.assertFalse(brain.nodes[brain.id_to_idx["s1#t001"]].archived)
        self.assertFalse(brain.nodes[brain.id_to_idx["s1#t002:fact0"]].archived)

    def test_superseding_lateral_inhibition_purge_and_sqlite_roundtrip(self):
        brain = CognitiveBrain(dim=64, min_cos_gate=0.45, min_z_gate=1.2)
        t0 = 1_750_000_000.0
        base_v = _unit_vec(77, 64)

        for d in range(12):
            brain.ingest_turn(
                Episode(
                    episode_id=f"bg#t{d:03d}", session_id="bg", turn_index=d, timestamp=t0 + d,
                    work_mode="discussion", workspace="", session_title="BG",
                    user_text=f"Unrelated gardening and cooking note {d}.",
                    assistant_text=f"General response about gardening note {d}.",
                    valence_hint=0.35,
                ),
                ep_vec=_unit_vec(200 + d, 64),
                auto_sleep_every=0,
            )

        old_ep = Episode(
            episode_id="c1#t000", session_id="c1", turn_index=0, timestamp=t0 + 100,
            work_mode="computer", workspace="", session_title="Keys",
            user_text="Testing synthetic keys in SDL2 pygame window.",
            assistant_text="Verified: synthetic keys do not reach SDL2.",
            memory_saves=["Computer mode: synthetic press_key does not reach SDL2/pygame windows."],
            valence_hint=0.85,
        )
        new_ep = Episode(
            episode_id="c1#t001", session_id="c1", turn_index=1, timestamp=t0 + 200,
            work_mode="computer", workspace="", session_title="Keys v1.13",
            user_text="Verified after upgrade to Marvin v1.13 in background.",
            assistant_text="Synthetic keys now work in background windows.",
            memory_saves=[
                "Verified (Marvin v1.13): synthetic press_key now works in background SDL2/pygame windows; previous limit no longer applies."
            ],
            valence_hint=0.90,
        )
        old_fv = _unit_vec(78, 64, base=base_v, noise=0.03)
        new_fv = _unit_vec(79, 64, base=base_v, noise=0.03)
        brain.ingest_turn(old_ep, ep_vec=_unit_vec(80, 64, base=base_v, noise=0.04), fact_vecs=[old_fv], auto_sleep_every=0)
        brain.ingest_turn(new_ep, ep_vec=_unit_vec(81, 64, base=base_v, noise=0.04), fact_vecs=[new_fv], auto_sleep_every=0)
        brain.consolidate(now_ts=t0 + 300)

        old_idx = brain.id_to_idx["c1#t000:fact0"]
        new_idx = brain.id_to_idx["c1#t001:fact0"]
        self.assertEqual(brain.supersedes_map.get(old_idx), new_idx)
        self.assertTrue(brain.superseded_fact_texts())

        # Querying with the old vector redirects activation to the newer truth.
        res = brain.recall("does press_key reach SDL2 pygame windows?", query_vec=old_fv, work_mode="computer", top_k=3)
        self.assertTrue(res.items)
        self.assertEqual(res.items[0].item_id, "c1#t001:fact0")
        self.assertNotIn("c1#t000:fact0", [it.item_id for it in res.items])

        # SQLite single-file roundtrip preserves everything.
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "brain.ncm.sqlite3"
            brain.save(p)
            reloaded = CognitiveBrain.load(p)
            self.assertEqual(len(reloaded.nodes), len(brain.nodes))
            self.assertEqual(reloaded.supersedes_map, brain.supersedes_map)

            # Purging session `c1` permanently removes its nodes and supersedes entries.
            removed = reloaded.purge_session("c1")
            self.assertEqual(removed, 4)
            self.assertNotIn("c1#t000:fact0", reloaded.id_to_idx)
            self.assertNotIn("c1#t001:fact0", reloaded.id_to_idx)
            self.assertEqual(reloaded.supersedes_map, {})


class CognitiveMemoryServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        data = copy.deepcopy(load_config().data)
        data["agent"].update(workspace=None, autonomy="auto")
        self.cfg = Config(data, self.root)

    def tearDown(self):
        cm.shutdown_root(self.cfg)
        self.temp.cleanup()

    def test_graceful_degradation_when_embeddings_unavailable(self):
        # Fresh temp dir has no bge-m3 weights -> must return empty immediately without raising.
        res = cm.recall_for_turn(self.cfg, "anything at all", work_mode="discussion")
        self.assertEqual(res.items, [])
        self.assertEqual(res.injected_tokens, 0)

    def test_service_backfill_recall_and_session_purge(self):
        import zlib

        def mock_embed(cfg_arg, texts):
            out = []
            for t in texts:
                vec = np.zeros(256, dtype=np.float32)
                for w in cm.extract_anchors(t):
                    vec[zlib.crc32(w.encode("utf-8")) % 256] += 1.0
                norm = float(np.linalg.norm(vec))
                out.append(vec / norm if norm else vec)
            return np.stack(out) if out else np.zeros((0, 256), dtype=np.float32)

        sessions = self.cfg.path("paths.sessions_dir")
        for sid, u_txt, a_txt in [
            ("20261201-100000-aa1111", "Remember my workstation uses Gigabyte Z890 motherboard and 64GB DDR5-6000 RAM.",
             "Noted: Gigabyte Z890 and 64GB DDR5-6000 RAM recorded."),
            ("20261202-100000-bb2222", "Explain sourdough fermentation hydration ratios.", "Standard hydration is 70 percent."),
            ("20261203-100000-cc3333", "Summarize gravel bicycle derailleur adjustment steps.", "Adjust high and low limit screws."),
            ("20261204-100000-dd4444", "Outline greenhouse tomato irrigation schedule.", "Water deeply twice per week."),
        ]:
            d = sessions / sid
            d.mkdir(parents=True)
            (d / "meta.json").write_text(json.dumps({"work_mode": "discussion", "title": sid, "updated": time.time()}), encoding="utf-8")
            rows = [{"role": "user", "content": u_txt}, {"role": "assistant", "content": a_txt}]
            (d / "messages.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

        with patch("harness.embedding_server.embed_texts", side_effect=mock_embed):
            result = cm.consolidate_now(self.cfg)
            self.assertGreaterEqual(result["overview"]["stats"]["total_nodes"], 4)
            self.assertTrue(self.cfg.cognitive_brain_path().is_file())

            hit = cm.recall_for_turn(self.cfg, "Which Gigabyte Z890 motherboard and DDR5 RAM do I have?", work_mode="discussion")
            self.assertTrue(hit.items)
            self.assertIn("Z890", hit.combined_text)

            miss = cm.recall_for_turn(self.cfg, "Compare TCP and UDP packet headers", work_mode="discussion")
            self.assertEqual(miss.items, [])

            # Deleting session purges it from the brain immediately.
            cm.request_session_purge(self.cfg, "20261201-100000-aa1111")
            after = cm.recall_for_turn(self.cfg, "Which Gigabyte Z890 motherboard and DDR5 RAM do I have?", work_mode="discussion")
            self.assertEqual(after.items, [])

    def test_web_api_cognitive_memory_diagnostics_endpoints(self):
        import zlib
        from fastapi.testclient import TestClient
        from harness.application import ApplicationService
        from harness.web_api import create_app

        def mock_embed(cfg_arg, texts):
            out = []
            for t in texts:
                vec = np.zeros(128, dtype=np.float32)
                for w in cm.extract_anchors(t):
                    vec[zlib.crc32(w.encode("utf-8")) % 128] += 1.0
                norm = float(np.linalg.norm(vec))
                out.append(vec / norm if norm else vec)
            return np.stack(out) if out else np.zeros((0, 128), dtype=np.float32)

        app_svc = ApplicationService(self.cfg, llm_factory=lambda c: None, manage_model=False)
        client = TestClient(create_app(self.cfg, service=app_svc))
        try:
            state = client.get("/api/state").json()
            self.assertIn("cognitive_memory", state)
            self.assertIn("stats", state["cognitive_memory"])
            with patch("harness.embedding_server.embed_texts", side_effect=mock_embed):
                ov = client.get("/api/cognitive-memory/overview")
                self.assertEqual(ov.status_code, 200)
                self.assertIn("hubs", ov.json())
                cons = client.post("/api/cognitive-memory/consolidate")
                self.assertEqual(cons.status_code, 200)
                self.assertIn("sleep", cons.json())
                bad = client.post("/api/cognitive-memory/resolve-conflict", json={"action": "unknown", "older_id": "x"})
                self.assertEqual(bad.status_code, 400)
                rst = client.post("/api/cognitive-memory/reset")
                self.assertEqual(rst.status_code, 200)
                self.assertIn("stats", rst.json())
        finally:
            app_svc.close()
            app_svc.models.wait(3)


if __name__ == "__main__":
    unittest.main()
