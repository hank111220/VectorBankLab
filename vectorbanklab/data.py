"""Pinned Matrix Market inputs and deterministic read-trace conversion."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"
CATALOG = ROOT / "data" / "catalog.json"
TRACE_COLUMNS = ("request_id", "arrival", "row", "column", "address", "coefficient")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def source_path(name: str) -> Path:
    item = catalog()["datasets"].get(name)
    if item is None:
        raise ValueError(f"Unknown dataset: {name}")
    path = SOURCE / item["filename"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned public input: {path}")
    actual = sha256(path)
    if actual != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {name}: {actual}")
    return path


def read_matrix(path: Path) -> tuple[int, int, list[tuple[int, int, str]]]:
    """Read a real coordinate Matrix Market file; expand symmetric entries."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as stream:
        header = stream.readline().strip().split()
        if len(header) != 5 or [x.lower() for x in header[:3]] != [
            "%%matrixmarket", "matrix", "coordinate"
        ]:
            raise ValueError("Expected Matrix Market coordinate data")
        field, symmetry = header[3].lower(), header[4].lower()
        if field != "real" or symmetry not in {"general", "symmetric"}:
            raise ValueError("Only real general or symmetric matrices are supported")
        shape = None
        entries: list[tuple[int, int, str]] = []
        for line in stream:
            stripped = line.strip()
            if not stripped or stripped.startswith("%"):
                continue
            parts = stripped.split()
            if shape is None:
                if len(parts) != 3:
                    raise ValueError("Invalid Matrix Market dimensions")
                rows, cols, stored = (int(x) for x in parts)
                if rows <= 0 or cols <= 0 or stored < 0:
                    raise ValueError("Invalid matrix shape")
                shape = (rows, cols, stored)
                continue
            if len(parts) != 3:
                raise ValueError("Invalid matrix entry")
            row, col = int(parts[0]) - 1, int(parts[1]) - 1
            value = Decimal(parts[2])
            if not (0 <= row < shape[0] and 0 <= col < shape[1]):
                raise ValueError("Matrix coordinate outside declared shape")
            if not value.is_finite():
                raise ValueError("Non-finite matrix value")
            entries.append((row, col, parts[2]))
            if symmetry == "symmetric" and row != col:
                entries.append((col, row, parts[2]))
        if shape is None or (len(entries) < shape[2]) or (
            symmetry == "general" and len(entries) != shape[2]
        ):
            raise ValueError("Matrix entry count does not match header")
        if symmetry == "symmetric":
            diagonals = sum(1 for r, c, _ in entries if r == c)
            if (len(entries) + diagonals) // 2 != shape[2]:
                raise ValueError("Symmetric matrix entry count does not match header")
        return shape[0], shape[1], sorted(entries, key=lambda x: (x[0], x[1]))


def prepare(name: str, out: Path, arrival_rate: int = 2) -> dict:
    if arrival_rate < 1:
        raise ValueError("arrival_rate must be positive")
    source = source_path(name)
    rows, cols, entries = read_matrix(source)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(TRACE_COLUMNS)
        for request_id, (row, col, coefficient) in enumerate(entries):
            writer.writerow((request_id, request_id // arrival_rate, row, col, col, coefficient))
    meta = {
        "dataset": name,
        "source_url": catalog()["datasets"][name]["url"],
        "source_sha256": sha256(source),
        "trace_sha256": sha256(out),
        "stored_nnz": catalog()["datasets"][name]["stored_nnz"],
        "requests": len(entries),
        "rows": rows,
        "columns": cols,
        "arrival_rate": arrival_rate,
        "conversion": "Expand symmetric entries, sort by (row,column), one independent read of x[column] per nonzero; x element address equals zero-based column; offered cycle=floor(request_id/arrival_rate).",
        "semantics": "A derived SpMV vector-read proxy, not a measured hardware trace.",
    }
    out.with_suffix(".meta.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return meta


def load_trace(path: Path) -> list[dict]:
    requests: list[dict] = []
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != TRACE_COLUMNS:
            raise ValueError(f"Trace requires columns: {', '.join(TRACE_COLUMNS)}")
        for ordinal, row in enumerate(reader):
            req = {
                "request_id": int(row["request_id"]),
                "arrival": int(row["arrival"]),
                "row": int(row["row"]),
                "column": int(row["column"]),
                "address": int(row["address"]),
                "coefficient": row["coefficient"],
            }
            if req["request_id"] != ordinal or min(
                req["arrival"], req["row"], req["column"], req["address"]
            ) < 0 or req["address"] != req["column"]:
                raise ValueError(f"Invalid trace row {ordinal + 2}")
            if requests and req["arrival"] < requests[-1]["arrival"]:
                raise ValueError("Trace arrivals must be nondecreasing")
            if not Decimal(req["coefficient"]).is_finite():
                raise ValueError("Non-finite trace coefficient")
            requests.append(req)
    if not requests:
        raise ValueError("Trace is empty")
    return requests


def semantic_digest(requests: list[dict]) -> str:
    """Exact deterministic weighted read total in original request order."""
    total = Decimal(0)
    for req in requests:
        x_value = Decimal((req["column"] * 17 + 11) % 101 + 1) / Decimal(101)
        total += Decimal(req["coefficient"]) * x_value
    return str(total)
