"""Development-only scheduler tuning and held-out factorial evaluation."""
from __future__ import annotations

import csv
import itertools
import json
import math
from collections import Counter
import tempfile
from pathlib import Path

from .data import catalog, load_trace, prepare, sha256
from .experiment import write_json
from .model import POLICIES, Config, bank_for, simulate, verify_simulation

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = ROOT / "configs" / "exploration.json"


def load_plan(path: Path) -> dict:
    plan = json.loads(path.read_text(encoding="utf-8"))
    if set(plan) != {"profile", "arrival_rate", "windows", "age_guards", "xor_shifts", "max_p95_ratio", "max_checks_per_request"}:
        raise ValueError("Exploration plan has missing or unexpected keys")
    base = Config.from_dict(plan["profile"])
    for key in ("windows", "age_guards", "xor_shifts"):
        values = plan[key]
        if not isinstance(values, list) or not values or any(type(x) is not int or x < 1 for x in values) or len(set(values)) != len(values):
            raise ValueError(f"{key} must be a nonempty list of distinct positive integers")
    if any(x > base.queue_capacity for x in plan["windows"]):
        raise ValueError("Every window must fit the queue")
    if type(plan["arrival_rate"]) is not int or plan["arrival_rate"] < 1:
        raise ValueError("arrival_rate must be a positive integer")
    for key in ("max_p95_ratio", "max_checks_per_request"):
        if type(plan[key]) not in (int, float) or not math.isfinite(plan[key]) or plan[key] <= 0:
            raise ValueError(f"{key} must be positive and finite")
    return plan


def candidate_specs(plan: dict) -> list[dict]:
    base = Config.from_dict(plan["profile"]).as_dict()
    specs = []
    for policy in POLICIES:
        windows = sorted(plan["windows"]) if policy.endswith("_window") else [base["window"]]
        guards = sorted(plan["age_guards"]) if policy.endswith("_window") else [base["age_guard"]]
        shifts = sorted(plan["xor_shifts"]) if policy.startswith("xor_") else [base["xor_shift"]]
        for window, guard, shift in itertools.product(windows, guards, shifts):
            config = {**base, "window": window, "age_guard": guard, "xor_shift": shift}
            Config.from_dict(config)
            identifier = f"{policy}-w{window}-g{guard}-x{shift}"
            specs.append({"id": identifier, "policy": policy, "config": config})
    return specs


def select_candidate(rows: list[dict], development: list[str], plan: dict) -> dict:
    """Select solely from development rows; equal-weight datasets and deterministic ties."""
    dev = set(development)
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        if row["dataset"] in dev:
            grouped.setdefault(row["candidate_id"], []).append(row)
    baseline = {r["dataset"]: r for r in rows if r["dataset"] in dev and r["baseline"]}
    if set(baseline) != dev:
        raise ValueError("Missing development baselines")
    ranking = []
    for identifier, items in grouped.items():
        if {x["dataset"] for x in items} != dev or len(items) != len(dev):
            raise ValueError(f"Incomplete development results for {identifier}")
        throughput_ratio = sum(baseline[x["dataset"]]["makespan_cycles"] / x["makespan_cycles"] for x in items) / len(items)
        p95_ratio = max(x["wait_p95_cycles"] / max(1, baseline[x["dataset"]]["wait_p95_cycles"]) for x in items)
        checks = max(x["checks_per_request"] for x in items)
        ranking.append({"candidate_id": identifier, "mean_throughput_ratio": throughput_ratio,
                        "worst_p95_ratio": p95_ratio, "worst_checks_per_request": checks,
                        "eligible": p95_ratio <= plan["max_p95_ratio"] and checks <= plan["max_checks_per_request"]})
    eligible = [r for r in ranking if r["eligible"]]
    if not eligible:
        raise ValueError("No candidate satisfies the development constraints")
    winner = sorted(eligible, key=lambda r: (-r["mean_throughput_ratio"], r["worst_p95_ratio"], r["worst_checks_per_request"], r["candidate_id"]))[0]
    return {"winner": winner["candidate_id"], "ranking": sorted(ranking, key=lambda r: r["candidate_id"])}


def evaluate(plan: dict) -> dict:
    data = catalog()["datasets"]
    dev = sorted(k for k, v in data.items() if v["split"] == "development")
    heldout = sorted(k for k, v in data.items() if v["split"] == "test")
    if not dev or not heldout or set(dev) & set(heldout):
        raise ValueError("Catalog requires separate development and test datasets")
    specs = candidate_specs(plan)
    base_id = next(s["id"] for s in specs if s["policy"] == "low_fifo")
    traces, metadata = {}, {}
    with tempfile.TemporaryDirectory() as temp:
        for name in dev + heldout:
            path = Path(temp) / f"{name}.csv"
            metadata[name] = prepare(name, path, plan["arrival_rate"])
            traces[name] = load_trace(path)

    def run(name: str, spec: dict) -> dict:
        cfg = Config.from_dict(spec["config"])
        result = simulate(traces[name], spec["policy"], cfg)
        errors = verify_simulation(traces[name], result, cfg)
        if errors:
            raise AssertionError(f"{name}/{spec['id']}: {errors}")
        summary = result["summary"]
        counts = Counter(bank_for(req["address"], spec["policy"], cfg) for req in traces[name])
        # Independent optimistic bounds: infinite lookahead, no queue restriction.
        count = len(traces[name])
        first, last = traces[name][0]["arrival"], traces[name][-1]["arrival"]
        lower_bound = max((count + cfg.issue_width - 1) // cfg.issue_width - 1 + cfg.bank_latency,
                          max(counts.values()) * cfg.bank_latency, last - first + cfg.bank_latency)
        if summary["makespan_cycles"] < lower_bound:
            raise AssertionError("Makespan violates the analytical lower bound")
        return {"optimistic_lower_bound_cycles": lower_bound,
                "makespan_over_lower_bound": summary["makespan_cycles"] / lower_bound,"dataset": name, "split": data[name]["split"], "candidate_id": spec["id"],
                "baseline": spec["id"] == base_id, **summary}

    dev_rows = [run(name, spec) for name in dev for spec in specs]
    selection = select_candidate(dev_rows, dev, plan)
    winner = next(x for x in specs if x["id"] == selection["winner"])
    # Evaluate all four mapping/scheduler combinations with identical selected resource parameters.
    factorial = [{"id": f"factorial-{policy}", "policy": policy, "config": winner["config"]} for policy in POLICIES]
    test_rows = [run(name, spec) for name in heldout for spec in factorial]
    return {"schema": 1, "plan": plan, "development_datasets": dev, "heldout_datasets": heldout,
            "input_provenance": metadata, "candidates": specs, "selection": selection,
            "selected_spec": winner, "development_results": dev_rows,
            "heldout_factorial_specs": factorial, "heldout_results": test_rows,
            "interpretation": "Software model on derived independent-read traces; not hardware measurement. Selection uses development data only. Factorial results are descriptive, not population estimates."}


def explore(out: Path, plan_path: Path = DEFAULT_PLAN) -> dict:
    plan = load_plan(plan_path)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Output directory must be empty: {out}")
    result = evaluate(plan)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "results.json", result)
    fields = ("dataset", "split", "candidate_id", "policy", "makespan_cycles", "throughput_requests_per_cycle", "wait_p95_cycles", "checks_per_request", "optimistic_lower_bound_cycles", "makespan_over_lower_bound", "semantic_digest")
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(result["development_results"] + result["heldout_results"])
    write_json(out / "manifest.json", {"schema": 1, "results.json": sha256(out / "results.json"), "results.csv": sha256(out / "results.csv")})
    return result


def verify_exploration(out: Path) -> dict:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    errors = []
    for name in ("results.json", "results.csv"):
        if sha256(out / name) != manifest.get(name):
            errors.append(f"Hash mismatch: {name}")
    saved = json.loads((out / "results.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temp:
        plan_path = Path(temp) / "plan.json"
        write_json(plan_path, saved["plan"])
        regenerated = Path(temp) / "regenerated"
        explore(regenerated, plan_path)
        for name in ("results.json", "results.csv"):
            if (out / name).read_bytes() != (regenerated / name).read_bytes():
                errors.append(f"Replay mismatch: {name}")
    if manifest.get("schema") != 1:
        errors.append("Unsupported manifest schema")
    return {"status": "PASS" if not errors else "FAIL", "development_runs": len(saved["development_results"]), "heldout_runs": len(saved["heldout_results"]), "errors": errors}
