"""Tests for factorial scheduling, selection isolation, and reproducibility."""
import json
import tempfile
import unittest
from pathlib import Path

from vectorbanklab.data import sha256
from vectorbanklab.explore import DEFAULT_PLAN, candidate_specs, explore, load_plan, select_candidate, verify_exploration
from vectorbanklab.model import Config, simulate, verify_simulation


class ExplorationTests(unittest.TestCase):
    def test_xor_window_uses_xor_and_bypasses_busy_head(self):
        cfg = Config.from_dict({"banks": 4, "issue_width": 2, "bank_latency": 1, "window": 4, "xor_shift": 2})
        trace = [{"request_id": i, "arrival": 0, "row": i, "column": c, "address": c, "coefficient": "1"} for i, c in enumerate([0, 5, 1, 4])]
        result = simulate(trace, "xor_window", cfg)
        self.assertEqual([x["bank"] for x in result["events"]], [0, 0, 1, 1])
        self.assertEqual(result["summary"]["makespan_cycles"], 2)
        self.assertEqual(verify_simulation(trace, result, cfg), [])

    def test_independent_queue_capacity_check(self):
        cfg = Config.from_dict({"banks": 4, "issue_width": 2, "bank_latency": 2, "window": 2, "queue_capacity": 2})
        trace = [{"request_id": i, "arrival": 0, "row": i, "column": 0, "address": 0, "coefficient": "1"} for i in range(4)]
        result = simulate(trace, "low_fifo", cfg)
        for event in result["events"]:
            event["admitted"] = 0
            event["upstream_wait"] = 0
            event["queue_wait"] = event["issue"]
        self.assertIn("Queue capacity exceeded", verify_simulation(trace, result, cfg))

    def test_selection_ignores_heldout_and_enforces_constraints(self):
        plan = {"max_p95_ratio": 1.25, "max_checks_per_request": 4}
        def row(dataset, ident, makespan, p95, checks, baseline=False):
            return {"dataset": dataset, "candidate_id": ident, "makespan_cycles": makespan,
                    "wait_p95_cycles": p95, "checks_per_request": checks, "baseline": baseline}
        rows = [row("dev", "base", 10, 10, 1, True), row("dev", "fast", 5, 11, 3),
                row("dev", "unsafe", 2, 20, 1), row("test", "unsafe", 1, 1, 1)]
        result = select_candidate(rows, ["dev"], plan)
        self.assertEqual(result["winner"], "fast")
        rows[-1]["makespan_cycles"] = 99999
        self.assertEqual(result, select_candidate(rows, ["dev"], plan))

    def test_real_public_data_replay_and_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "explore"
            result = explore(out)
            self.assertEqual(len(result["development_results"]), len(candidate_specs(load_plan(DEFAULT_PLAN))) * 2)
            self.assertEqual(len(result["heldout_results"]), 12)
            self.assertEqual(verify_exploration(out)["status"], "PASS")
            path = out / "results.csv"
            path.write_text(path.read_text(encoding="utf-8").replace("low_fifo", "bad_fifo", 1), encoding="utf-8")
            manifest_path = out / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["results.csv"] = sha256(path)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIn("Replay mismatch: results.csv", verify_exploration(out)["errors"])


if __name__ == "__main__":
    unittest.main()
