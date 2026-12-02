"""Experiment orchestration, immutable input snapshots, and result verification."""

from __future__ import annotations

import ast
import csv
import json
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .data import catalog, load_trace, prepare, sha256
from .model import BASELINE_POLICIES, Config, simulate, verify_simulation


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "configs" / "suite.json"
EVENT_COLUMNS = (
    "request_id", "arrival", "admitted", "issue", "complete", "row", "column",
    "address", "coefficient", "policy", "bank", "upstream_wait", "queue_wait", "total_wait"
)
CYCLE_COLUMNS = ("cycle", "admitted", "queue_end", "issued", "banks", "request_ids")


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def write_csv(path: Path, rows: list[dict], columns: tuple[str, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_suite(path: Path = SUITE) -> dict:
    suite = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(suite.get("datasets"), list) or not suite["datasets"]:
        raise ValueError("Suite requires a nonempty datasets list")
    if set(suite["datasets"]) != set(catalog()["datasets"]):
        raise ValueError("Suite datasets must match the pinned catalog exactly")
    if suite.get("policies") != list(BASELINE_POLICIES):
        raise ValueError("Suite must compare all three registered policies")
    if not isinstance(suite.get("arrival_rate"), int) or suite["arrival_rate"] < 1:
        raise ValueError("Suite arrival_rate must be positive")
    if not isinstance(suite.get("profiles"), dict) or not suite["profiles"]:
        raise ValueError("Suite needs resource profiles")
    for config in suite["profiles"].values():
        Config.from_dict(config)
    return suite


def run_one(trace: Path, policy: str, config: Config, out: Path) -> dict:
    requests = load_trace(trace)
    result = simulate(requests, policy, config)
    errors = verify_simulation(requests, result, config)
    if errors:
        raise AssertionError("; ".join(errors))
    out.mkdir(parents=True, exist_ok=True)
    summary = {**result["summary"], "input_sha256": sha256(trace), "config": config.as_dict(), "version": __version__}
    write_json(out / "summary.json", summary)
    write_csv(out / "events.csv", result["events"], EVENT_COLUMNS)
    write_csv(out / "cycles.csv", result["cycles"], CYCLE_COLUMNS)
    return {
        "summary": summary,
        "files": {name: sha256(out / name) for name in ("summary.json", "events.csv", "cycles.csv")},
    }


def benchmark(out: Path, suite_path: Path = SUITE) -> dict:
    suite = load_suite(suite_path)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Output directory must be empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "suite.json", suite)
    manifest = {
        "schema": 2,
        "version": __version__,
        "suite_sha256": sha256(out / "suite.json"),
        "inputs": {},
        "runs": {},
    }
    summaries: list[dict] = []
    for dataset in suite["datasets"]:
        trace = out / "inputs" / f"{dataset}.csv"
        meta = prepare(dataset, trace, suite["arrival_rate"])
        manifest["inputs"][dataset] = {
            "trace_sha256": meta["trace_sha256"],
            "metadata_sha256": sha256(trace.with_suffix(".meta.json")),
            "source_sha256": meta["source_sha256"],
            "split": catalog()["datasets"][dataset]["split"],
            "requests": meta["requests"],
        }
        for profile_name, raw_config in suite["profiles"].items():
            config = Config.from_dict(raw_config)
            for policy in suite["policies"]:
                rel = Path("runs") / dataset / profile_name / policy
                entry = run_one(trace, policy, config, out / rel)
                key = f"{dataset}/{profile_name}/{policy}"
                manifest["runs"][key] = {"directory": str(rel).replace("\\", "/"), **entry["files"]}
                summaries.append({"dataset": dataset, "split": manifest["inputs"][dataset]["split"], "profile": profile_name, **entry["summary"]})
    write_csv(
        out / "summary.csv", summaries,
        (
            "dataset", "split", "profile", "policy", "request_count", "makespan_cycles",
            "throughput_requests_per_cycle", "wait_p50_cycles", "wait_p95_cycles",
            "wait_max_cycles", "mean_wait_cycles", "mean_upstream_wait_cycles",
            "mean_queue_wait_cycles", "issue_slot_utilization", "bank_occupancy_fraction",
            "candidate_checks", "checks_per_request", "bypasses", "age_guard_stalls",
            "semantic_digest", "input_sha256", "config", "version"
        ),
    )
    manifest["summary_sha256"] = sha256(out / "summary.csv")
    write_json(out / "manifest.json", manifest)
    report = verify(out)
    if report["status"] != "PASS":
        raise AssertionError(report["errors"])
    write_json(out / "verification.json", report)
    return {"manifest": manifest, "verification": report, "summary_rows": summaries}


def verify(out: Path) -> dict:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    suite = json.loads((out / "suite.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    expected_summary_rows: dict[tuple[str, str, str], dict] = {}
    expected_inputs = set(suite.get("datasets", []))
    expected_runs = {f"{dataset}/{profile}/{policy}" for dataset in expected_inputs
                     for profile in suite.get("profiles", {}) for policy in suite.get("policies", [])}
    if set(manifest.get("inputs", {})) != expected_inputs:
        errors.append("Manifest input coverage mismatch")
    if set(manifest.get("runs", {})) != expected_runs:
        errors.append("Manifest run coverage mismatch")
    if manifest.get("schema") != 2:
        errors.append("Unsupported manifest schema")
    if sha256(out / "summary.csv") != manifest.get("summary_sha256"):
        errors.append("Summary CSV hash mismatch")
    if sha256(out / "suite.json") != manifest["suite_sha256"]:
        errors.append("Suite hash mismatch")
    for dataset, entry in manifest["inputs"].items():
        trace = out / "inputs" / f"{dataset}.csv"
        if sha256(trace) != entry["trace_sha256"]:
            errors.append(f"Input hash mismatch: {dataset}")
        meta = trace.with_suffix(".meta.json")
        if sha256(meta) != entry["metadata_sha256"]:
            errors.append(f"Input metadata hash mismatch: {dataset}")
        if sha256(out_source(dataset)) != entry["source_sha256"]:
            errors.append(f"Source hash mismatch: {dataset}")
    for key, entry in manifest["runs"].items():
        dataset, profile, policy = key.split("/")
        folder = out / entry["directory"]
        for filename in ("summary.json", "events.csv", "cycles.csv"):
            if sha256(folder / filename) != entry[filename]:
                errors.append(f"Result hash mismatch: {key}/{filename}")
        with (folder / "events.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        events = []
        for row in rows:
            events.append({k: int(v) if k not in {"coefficient", "policy"} else v for k, v in row.items()})
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        expected_summary_rows[(dataset, profile, policy)] = {
            "dataset": dataset,
            "split": manifest["inputs"][dataset]["split"],
            "profile": profile,
            **summary,
        }
        if summary["policy"] != policy:
            errors.append(f"Policy mismatch: {key}")
        requests = load_trace(out / "inputs" / f"{dataset}.csv")
        config = Config.from_dict(summary["config"])
        errors.extend(f"{key}: {message}" for message in verify_simulation(
            requests, {"events": events, "summary": summary}, config
        ))
        if summary["request_count"] != len(events):
            errors.append(f"Count metric mismatch: {key}")
        if summary["makespan_cycles"] != max(x["complete"] for x in events) - requests[0]["arrival"]:
            errors.append(f"Makespan metric mismatch: {key}")
        if summary["input_sha256"] != manifest["inputs"][dataset]["trace_sha256"]:
            errors.append(f"Input reference mismatch: {key}")
        if summary["config"] != suite["profiles"][profile]:
            errors.append(f"Profile mismatch: {key}")
        expected = simulate(requests, policy, config)
        if events != expected["events"]:
            errors.append(f"Event replay mismatch: {key}")
        with (folder / "cycles.csv").open(newline="", encoding="utf-8") as stream:
            actual_cycles = list(csv.DictReader(stream))
        expected_cycles = [
            {column: str(row[column]) for column in CYCLE_COLUMNS}
            for row in expected["cycles"]
        ]
        if actual_cycles != expected_cycles:
            errors.append(f"Cycle replay mismatch: {key}")
        if any(summary.get(metric) != value for metric, value in expected["summary"].items()):
            errors.append(f"Metric replay mismatch: {key}")
    with (out / "summary.csv").open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        actual_summary_rows = list(reader)
        columns = tuple(reader.fieldnames or ())
    actual_keys = [(r.get("dataset"), r.get("profile"), r.get("policy")) for r in actual_summary_rows]
    if expected_summary_rows and set(columns) != set(next(iter(expected_summary_rows.values()))):
        errors.append("Summary table columns mismatch")
    if len(actual_keys) != len(set(actual_keys)) or set(actual_keys) != set(expected_summary_rows):
        errors.append("Summary table keys mismatch")
    else:
        for row in actual_summary_rows:
            key = (row["dataset"], row["profile"], row["policy"])
            expected_row = expected_summary_rows[key]
            try:
                config_matches = ast.literal_eval(row.get("config", "")) == expected_row["config"]
            except (ValueError, SyntaxError):
                config_matches = False
            if not config_matches or any(
                row.get(column) != str(expected_row.get(column))
                for column in columns if column != "config"
            ):
                errors.append(f"Summary table value mismatch: {'/'.join(key)}")
    return {"status": "PASS" if not errors else "FAIL", "datasets": len(manifest["inputs"]), "runs": len(manifest["runs"]), "errors": sorted(set(errors))}


def out_source(dataset: str) -> Path:
    from .data import source_path
    return source_path(dataset)
