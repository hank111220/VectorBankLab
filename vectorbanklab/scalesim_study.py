"""Public-matrix experiments using a modified SCALE-Sim v3 read buffer."""
from __future__ import annotations

import csv
import json
import math
import sys
import tempfile
from pathlib import Path

from .data import catalog, load_trace, prepare, sha256
from .experiment import write_json

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "vendor" / "scalesim_v3"
UPSTREAM_REVISION = "f79d7bc39a80a21fc35bc667967b76a15b311f49"


def _dependencies():
    try:
        import numpy as np
        import tqdm  # noqa: F401 -- required by the upstream read buffer
    except ImportError as exc:
        raise RuntimeError("SCALE-Sim requires dependencies: python -m pip install -r requirements-scalesim.txt") from exc
    sys.path.insert(0, str(UPSTREAM))
    from scalesim.memory.read_buffer import read_buffer
    from scalesim.memory.read_port import read_port
    return np, read_buffer, read_port


def oracle_records(requests: list[dict], mapping: str, shift: int) -> list[dict]:
    """Independent closed-form check for a resident, contiguous vector and width-two batches."""
    records = []
    accumulated = 0
    for offset in range(0, len(requests), 2):
        batch = requests[offset:offset + 2]
        lines = [set() for _ in range(4)]
        for request in batch:
            address = request["address"]
            line, column = divmod(address, 16)
            bank = column // 4
            if mapping == "line_xor":
                bank ^= (line >> shift) & 3
            lines[bank].add(line)
        counts = [len(bank) for bank in lines]
        extra = max(counts) - 1
        accumulated += extra
        cycle = offset // 2
        records.append({"batch": cycle, "arrival_cycle": cycle, "distinct_lines_per_bank": counts,
                        "extra_cycles": extra, "completion_cycle": cycle + 1 + accumulated,
                        "read_count": len(batch)})
    return records


def run_buffer(requests: list[dict], columns: int, mapping: str, shift: int = 0) -> dict:
    np, read_buffer, read_port = _dependencies()
    if mapping not in ("original", "line_xor") or type(shift) is not int or shift < 0:
        raise ValueError("Invalid mapping or XOR shift")
    if not requests or columns < 1 or any(r["address"] < 0 or r["address"] >= columns for r in requests):
        raise ValueError("Requests must address the declared matrix columns")
    # Preserve the pinned trace order and offered arrival time; width is two reads per batch.
    batches = (len(requests) + 1) // 2
    demands = np.full((batches, 2), -1, dtype=np.int64)
    arrival = np.zeros((batches, 1), dtype=np.int64)
    for i, req in enumerate(requests):
        if req["request_id"] != i or req["arrival"] != i // 2:
            raise ValueError("Expected the fixed two-read-per-cycle trace")
        demands[i // 2, i % 2] = req["address"]
        arrival[i // 2, 0] = req["arrival"]
    # A deterministic resident vector isolates the upstream SRAM read path from prefetch misses.
    vector = np.arange(columns, dtype=np.int64).reshape(1, -1)
    capacity = math.ceil((columns + 16) / 0.9) + 16
    backing = read_port()
    backing.set_params(1)
    buffer = read_buffer()
    buffer.set_params(backing, total_size_bytes=capacity, word_size=1, active_buf_frac=0.9,
                      hit_latency=1, backing_buf_bw=16, num_bank=4, num_port=1,
                      enable_layout_evaluation=True, bank_mapping=mapping, bank_xor_shift=shift,
                      collect_bank_stats=True)
    buffer.set_fetch_matrix(vector)
    miss_count = 0
    upstream_prefetch = buffer.new_prefetch
    def counted_prefetch():
        nonlocal miss_count
        miss_count += 1
        return upstream_prefetch()
    buffer.new_prefetch = counted_prefetch
    served = buffer.service_reads(demands, arrival)
    if miss_count:
        raise AssertionError("Resident-vector workload triggered a demand-time prefetch")
    if len(served) != batches or len(buffer.bank_batch_stats) != batches:
        raise AssertionError("Upstream buffer did not return one record per batch")
    records = []
    for i, stat in enumerate(buffer.bank_batch_stats):
        counts = stat["distinct_lines_per_bank"]
        expected_extra = math.ceil(max(counts) / buffer.num_port) - 1
        if stat["batch"] != i or stat["arrival_cycle"] != i or stat["extra_cycles"] != expected_extra:
            raise AssertionError("Bank demand or cycle invariant failed")
        complete = int(np.asarray(served[i]).item())
        if complete < i:
            raise AssertionError("Read completion precedes arrival")
        records.append({**stat, "completion_cycle": complete, "read_count": int((demands[i] != -1).sum())})
    if records != oracle_records(requests, mapping, shift):
        raise AssertionError("Independent resident-vector bank oracle mismatch")
    return {"mapping": mapping, "xor_shift": shift, "requests": len(requests), "batches": batches,
            "extra_conflict_cycles": sum(x["extra_cycles"] for x in records),
            "last_completion_cycle": records[-1]["completion_cycle"], "batch_records": records}


def evaluate() -> dict:
    datasets = catalog()["datasets"]
    development = sorted(k for k, v in datasets.items() if v["split"] == "development")
    test = sorted(k for k, v in datasets.items() if v["split"] == "test")
    if not development or not test or set(development) & set(test):
        raise ValueError("Development and test splits must be disjoint")
    traces, inputs = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for name in development + test:
            target = Path(tmp) / f"{name}.csv"
            inputs[name] = prepare(name, target, arrival_rate=2)
            traces[name] = load_trace(target)
    results = []
    def one(name: str, mapping: str, shift: int) -> dict:
        return {"dataset": name, "split": datasets[name]["split"],
                **run_buffer(traces[name], inputs[name]["columns"], mapping, shift)}
    for name in development:
        results.append(one(name, "original", 0))
        results.extend(one(name, "line_xor", shift) for shift in (0, 1, 2))
    scores = []
    for shift in (0, 1, 2):
        ratios = []
        for name in development:
            base = next(r for r in results if r["dataset"] == name and r["mapping"] == "original")
            candidate = next(r for r in results if r["dataset"] == name and r["mapping"] == "line_xor" and r["xor_shift"] == shift)
            ratios.append(candidate["extra_conflict_cycles"] / max(1, base["extra_conflict_cycles"]))
        scores.append({"shift": shift, "mean_conflict_ratio": sum(ratios) / len(ratios)})
    winner = min(scores, key=lambda s: (s["mean_conflict_ratio"], s["shift"]))["shift"]
    for name in test:
        results.append(one(name, "original", 0))
        results.append(one(name, "line_xor", winner))
    return {"schema": 1, "upstream_repository": "https://github.com/scalesim-project/scale-sim-v3",
            "upstream_commit": UPSTREAM_REVISION, "source_module": "scalesim/memory/read_buffer.py",
            "modified_source_sha256": sha256(UPSTREAM / "scalesim/memory/read_buffer.py"),
            "study_source_sha256": sha256(Path(__file__)),
            "model": {"banks": 4, "ports_per_bank": 1, "backing_bandwidth": 16, "arrival_rate": 2,
                      "resident_vector": "all matrix column indices; no active-buffer misses during demand service",
                      "address_unit": "element index", "selection": "minimum mean development conflict-cycle ratio; ties choose smaller shift"},
            "input_provenance": inputs, "development_datasets": development, "test_datasets": test,
            "development_scores": scores, "selected_shift": winner, "results": results,
            "limits": "SCALE-Sim SRAM read-buffer model with public-matrix-derived proxy traces; not RTL, measured hardware, RISC-V instruction execution or a population estimate. Test inputs were also reported in the older VectorBankLab study."}


def run_study(out: Path) -> dict:
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Output directory must be empty: {out}")
    value = evaluate()
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "results.json", value)
    fields = ("dataset", "split", "mapping", "xor_shift", "requests", "batches", "extra_conflict_cycles", "last_completion_cycle")
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader();writer.writerows(value["results"])
    write_json(out / "manifest.json", {"schema": 1, "results.json": sha256(out / "results.json"), "summary.csv": sha256(out / "summary.csv")})
    return value


def verify_study(out: Path) -> dict:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    errors = []
    if manifest.get("schema") != 1:
        errors.append("Unsupported manifest schema")
    for name in ("results.json", "summary.csv"):
        if sha256(out / name) != manifest.get(name):
            errors.append(f"Hash mismatch: {name}")
    with tempfile.TemporaryDirectory() as tmp:
        regenerated = Path(tmp) / "replay"
        run_study(regenerated)
        for name in ("results.json", "summary.csv"):
            if (out / name).read_bytes() != (regenerated / name).read_bytes():
                errors.append(f"Replay mismatch: {name}")
    return {"status": "PASS" if not errors else "FAIL", "errors": errors}
