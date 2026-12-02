"""Behavioral checks for source conversion, bank constraints, and integrity."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from vectorbanklab.data import catalog, load_trace, prepare, read_matrix, sha256, source_path
from vectorbanklab.experiment import benchmark, verify
from vectorbanklab.model import Config, simulate, verify_simulation
from vectorbanklab.report import generate


class MatrixTests(unittest.TestCase):
    def test_public_source_shape_and_split(self):
        items = catalog()["datasets"]
        self.assertEqual(sum(x["split"] == "development" for x in items.values()), 2)
        self.assertEqual(sum(x["split"] == "test" for x in items.values()), 3)
        rows, cols, entries = read_matrix(source_path("bcsstk01"))
        self.assertEqual((rows, cols, len(entries)), (48, 48, 400))

    def test_conversion_is_deterministic_and_semantic(self):
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / "a.csv"
            b = Path(folder) / "b.csv"
            meta_a = prepare("west0067", a, 2)
            meta_b = prepare("west0067", b, 2)
            self.assertEqual(meta_a["trace_sha256"], meta_b["trace_sha256"])
            trace = load_trace(a)
            self.assertEqual(len(trace), 294)
            self.assertEqual([x["request_id"] for x in trace], list(range(294)))
            self.assertTrue(all(x["address"] == x["column"] for x in trace))


class ModelTests(unittest.TestCase):
    @staticmethod
    def tiny():
        return [
            {"request_id": i, "arrival": 0, "row": i, "column": col, "address": col, "coefficient": "1"}
            for i, col in enumerate((0, 4, 1, 5))
        ]

    def test_window_bypasses_conflict_and_preserves_values(self):
        cfg = Config.from_dict({"banks": 4, "issue_width": 2, "bank_latency": 1, "window": 4})
        trace = self.tiny()
        fifo = simulate(trace, "low_fifo", cfg)
        window = simulate(trace, "low_window", cfg)
        self.assertEqual(fifo["summary"]["makespan_cycles"], 3)
        self.assertEqual(window["summary"]["makespan_cycles"], 2)
        self.assertEqual(fifo["summary"]["semantic_digest"], window["summary"]["semantic_digest"])
        self.assertEqual(verify_simulation(trace, window, cfg), [])

    def test_single_port_violation_detected(self):
        cfg = Config.from_dict({"banks": 4, "issue_width": 2, "bank_latency": 2, "window": 4})
        trace = self.tiny()
        result = simulate(trace, "low_window", cfg)
        result["events"][2]["bank"] = result["events"][0]["bank"]
        self.assertIn("Bank mapping changed", verify_simulation(trace, result, cfg))

    def test_age_guard_and_finite_queue_complete(self):
        cfg = Config.from_dict({"banks": 4, "issue_width": 2, "bank_latency": 3, "queue_capacity": 2, "window": 2, "age_guard": 1})
        trace = self.tiny()
        result = simulate(trace, "low_window", cfg)
        self.assertEqual(len(result["events"]), 4)
        self.assertEqual(verify_simulation(trace, result, cfg), [])


class PackageTests(unittest.TestCase):
    def test_report_uses_the_saved_run_version(self):
        source = Path(__file__).resolve().parents[1] / "evidence" / "results-0.1.0" / "summary.csv"
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "summary.csv"
            with source.open(newline="", encoding="utf-8") as stream:
                reader = csv.DictReader(stream)
                rows = list(reader)
                fields = reader.fieldnames
            for version in ("0.1.0", "0.2.0"):
                for row in rows:
                    row["version"] = version
                with target.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
                    writer.writeheader()
                    writer.writerows(rows)
                report = generate(Path(folder)).read_text(encoding="utf-8")
                self.assertIn(f"Engineering evaluation · version {version}", report)

    def test_manifest_must_cover_every_run(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            benchmark(out)
            path = out / "manifest.json"
            manifest = json.loads(path.read_text())
            del manifest["runs"]["bcsstk01/base/low_fifo"]
            path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIn("Manifest run coverage mismatch", verify(out)["errors"])

    def test_manifest_detects_modified_result(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            benchmark(out)
            self.assertEqual(verify(out)["status"], "PASS")
            target = out / "runs" / "bcsstk01" / "base" / "low_fifo" / "summary.json"
            summary = json.loads(target.read_text())
            summary["makespan_cycles"] += 1
            target.write_text(json.dumps(summary))
            report = verify(out)
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any("hash mismatch" in x.lower() for x in report["errors"]))

    def test_replay_detects_consistent_metric_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            benchmark(out)
            key = "bcsstk01/base/low_fifo"
            target = out / "runs" / key / "summary.json"
            summary = json.loads(target.read_text())
            summary["candidate_checks"] += 1
            target.write_text(json.dumps(summary), encoding="utf-8")
            manifest_path = out / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["runs"][key]["summary.json"] = sha256(target)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIn(f"Metric replay mismatch: {key}", verify(out)["errors"])

    def test_summary_table_has_integrity_check(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            benchmark(out)
            target = out / "summary.csv"
            target.write_text(target.read_text().replace("low_fifo", "bad_fifo", 1))
            self.assertIn("Summary CSV hash mismatch", verify(out)["errors"])

    def test_summary_table_must_match_run_records(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            benchmark(out)
            target = out / "summary.csv"
            target.write_text(target.read_text().replace("1.5686274509803921", "1.9", 1))
            manifest_path = out / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["summary_sha256"] = sha256(target)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertIn("Summary table value mismatch: bcsstk01/base/low_fifo", verify(out)["errors"])


if __name__ == "__main__":
    unittest.main()
