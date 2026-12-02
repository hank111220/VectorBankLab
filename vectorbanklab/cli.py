"""Command-line entry points for the reproducible workflow."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path

from .data import catalog, prepare
from .experiment import SUITE, benchmark, run_one, verify
from .explore import DEFAULT_PLAN, explore, verify_exploration
from .model import Config, POLICIES
from .report import generate
from .web import serve


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vectorbanklab", description="Shared-bank mapping and arbitration evaluation")
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Check Python and pinned public inputs")
    prep = commands.add_parser("prepare", help="Convert one pinned Matrix Market file to an independent-read trace")
    prep.add_argument("--dataset", choices=sorted(catalog()["datasets"]), required=True)
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--arrival-rate", type=int, default=2)
    run = commands.add_parser("run", help="Run one policy on one prepared trace")
    run.add_argument("--input", type=Path, required=True)
    run.add_argument("--policy", choices=POLICIES, required=True)
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    batch = commands.add_parser("benchmark", help="Run the fixed comparison suite")
    batch.add_argument("--suite", type=Path, default=SUITE)
    batch.add_argument("--out", type=Path, required=True)
    search = commands.add_parser("explore", help="Tune on development inputs and evaluate on held-out inputs")
    search.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    search.add_argument("--out", type=Path, required=True)
    search_check = commands.add_parser("verify-explore", help="Replay and verify an exploration")
    search_check.add_argument("--run-dir", type=Path, required=True)
    upstream = commands.add_parser("scalesim", help="Run the modified SCALE-Sim SRAM study")
    upstream.add_argument("--out", type=Path, required=True)
    upstream_check = commands.add_parser("verify-scalesim", help="Replay the modified SCALE-Sim study")
    upstream_check.add_argument("--run-dir", type=Path, required=True)
    check = commands.add_parser("verify", help="Check file hashes and scheduling invariants")
    check.add_argument("--run-dir", type=Path, required=True)
    report = commands.add_parser("report", help="Generate a static local results page")
    report.add_argument("--run-dir", type=Path, required=True)
    local = commands.add_parser("serve", help="Serve one run's static report on localhost")
    local.add_argument("--run-dir", type=Path, required=True)
    local.add_argument("--port", type=int, default=8765)
    demo = commands.add_parser("demo", help="Run, verify, and report with the bundled suite")
    demo.add_argument("--out", type=Path, default=Path("runs") / "demo")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "doctor":
            from .data import source_path
            if sys.version_info < (3, 11):
                raise RuntimeError("Python 3.11 or newer is required")
            for name in catalog()["datasets"]:
                source_path(name)
            print(json.dumps({"status": "PASS", "python": platform.python_version(), "platform": platform.platform(), "pinned_inputs": len(catalog()["datasets"])}))
        elif args.command == "prepare":
            print(json.dumps(prepare(args.dataset, args.out, args.arrival_rate)))
        elif args.command == "run":
            raw = json.loads(args.config.read_text(encoding="utf-8"))
            print(json.dumps(run_one(args.input, args.policy, Config.from_dict(raw), args.out)["summary"]))
        elif args.command == "benchmark":
            result = benchmark(args.out, args.suite)
            print(json.dumps(result["verification"]))
        elif args.command == "explore":
            result = explore(args.out, args.plan)
            print(json.dumps({"status": "PASS", "selected": result["selection"]["winner"], "development_runs": len(result["development_results"]), "heldout_runs": len(result["heldout_results"])}))
        elif args.command == "verify-explore":
            result = verify_exploration(args.run_dir)
            print(json.dumps(result))
            return 0 if result["status"] == "PASS" else 1
        elif args.command == "scalesim":
            from .scalesim_study import run_study
            result = run_study(args.out)
            print(json.dumps({"status": "PASS", "upstream_commit": result["upstream_commit"], "selected_shift": result["selected_shift"], "runs": len(result["results"])}))
        elif args.command == "verify-scalesim":
            from .scalesim_study import verify_study
            result = verify_study(args.run_dir)
            print(json.dumps(result))
            return 0 if result["status"] == "PASS" else 1
        elif args.command == "verify":
            result = verify(args.run_dir)
            print(json.dumps(result))
            return 0 if result["status"] == "PASS" else 1
        elif args.command == "report":
            print(generate(args.run_dir))
        elif args.command == "serve":
            serve(args.run_dir, args.port)
        elif args.command == "demo":
            result = benchmark(args.out)
            print(json.dumps(result["verification"]))
            print(generate(args.out))
        return 0
    except (ValueError, FileNotFoundError, FileExistsError, AssertionError, RuntimeError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
