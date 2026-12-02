"""Static, local, read-only experiment report."""

from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from pathlib import Path


def pct_change(new: float, old: float) -> float:
    return 100 * (new - old) / old if old else 0.0


def generate(run_dir: Path) -> Path:
    with (run_dir / "summary.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    versions = {row.get("version", "") for row in rows}
    if len(versions) != 1 or not next(iter(versions)):
        raise ValueError("Summary must contain one nonempty software version")
    version = html.escape(next(iter(versions)))
    grouped: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for row in rows:
        grouped[(row["dataset"], row["profile"])][row["policy"]] = row
    table_rows = []
    for (dataset, profile), policies in grouped.items():
        baseline = policies["low_fifo"]
        candidate = policies["low_window"]
        for policy in ("low_fifo", "xor_fifo", "low_window"):
            item = policies[policy]
            throughput = float(item["throughput_requests_per_cycle"])
            delta = pct_change(throughput, float(baseline["throughput_requests_per_cycle"]))
            css = "candidate" if policy == "low_window" else ""
            table_rows.append(
                f'<tr class="{css}"><td>{html.escape(dataset)}</td><td>{html.escape(item["split"])}</td>'
                f'<td>{html.escape(profile)}</td><td>{html.escape(policy)}</td>'
                f'<td>{int(item["request_count"]):,}</td><td>{int(item["makespan_cycles"]):,}</td>'
                f'<td>{throughput:.4f}</td><td>{delta:+.1f}%</td>'
                f'<td>{int(item["wait_p95_cycles"])}</td><td>{float(item["issue_slot_utilization"]):.1%}</td>'
                f'<td>{float(item["checks_per_request"]):.2f}</td></tr>'
            )
    bars = []
    max_tp = max(float(r["throughput_requests_per_cycle"]) for r in rows)
    x = 40
    y = 36
    for (dataset, profile), policies in grouped.items():
        bars.append(f'<text x="{x}" y="{y}" class="group">{html.escape(dataset)} · {html.escape(profile)}</text>')
        y += 15
        for policy, color in (("low_fifo", "#71839b"), ("xor_fifo", "#54a5b5"), ("low_window", "#d5a048")):
            value = float(policies[policy]["throughput_requests_per_cycle"])
            width = 620 * value / max_tp if max_tp else 0
            bars.append(f'<text x="{x}" y="{y+13}" class="label">{policy}</text>')
            bars.append(f'<rect x="{x+112}" y="{y}" width="{width:.1f}" height="18" rx="3" fill="{color}"/>')
            bars.append(f'<text x="{x+120+width:.1f}" y="{y+13}" class="value">{value:.3f}</text>')
            y += 24
        y += 16
    chart = (
        f'<svg viewBox="0 0 900 {y+20}" role="img" aria-label="Throughput by dataset, profile and policy">'
        '<style>.group{font:600 13px system-ui;fill:#14283f}.label,.value{font:12px system-ui;fill:#35465a}</style>'
        + "".join(bars) + "</svg>"
    )
    test_groups = [x for (dataset, _), x in grouped.items() if x["low_fifo"]["split"] == "test"]
    deltas = [
        pct_change(float(group["low_window"]["throughput_requests_per_cycle"]),
                   float(group["low_fifo"]["throughput_requests_per_cycle"]))
        for group in test_groups
    ]
    mean_delta = sum(deltas) / len(deltas)
    wins = sum(x > 0 for x in deltas)
    title = "VectorBankLab | shared-bank evaluation"
    page = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
:root{{--navy:#15283d;--ink:#192739;--muted:#596a7c;--line:#d9e2eb;--gold:#d5a048}}
*{{box-sizing:border-box}}body{{margin:0;background:#f5f7fa;color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
header{{background:var(--navy);color:white;padding:32px max(24px,calc((100vw - 1180px)/2)) 26px}}header h1{{margin:4px 0;font-size:32px;font-weight:650}}
header p{{margin:6px 0;color:#d9e6f0}}main{{max-width:1180px;margin:28px auto;padding:0 22px 60px}}
.eyebrow{{font-size:11px;letter-spacing:.17em;text-transform:uppercase;color:#aebfd0}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:0 0 28px}}.metric{{background:white;border:1px solid var(--line);border-top:3px solid var(--gold);padding:17px 20px}}
.metric b{{display:block;font-size:27px;color:var(--navy)}}.metric span{{color:var(--muted);font-size:13px}}
section{{background:white;border:1px solid var(--line);margin-bottom:20px;padding:22px 24px}}h2{{font-size:20px;margin:0 0 14px;color:var(--navy)}}
p{{margin:10px 0}}.small{{font-size:13px;color:var(--muted)}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right}}th:nth-child(-n+4),td:nth-child(-n+4){{text-align:left}}th{{background:#edf2f7;color:#263b52;font-size:12px}}
tr.candidate{{background:#fff9ed}}svg{{max-width:100%;height:auto}}code{{background:#eff3f7;padding:2px 4px}}@media(max-width:700px){{.grid{{grid-template-columns:1fr}}section{{padding:18px}}}}
</style></head><body><header><div class="eyebrow">Engineering evaluation · version {version}</div><h1>VectorBankLab</h1>
<p>Reproducible shared-bank mapping and arbitration experiments on public-matrix-derived read traces</p></header><main>
<div class="grid"><div class="metric"><span>Held-out profile × dataset cases</span><b>{len(deltas)}</b></div>
<div class="metric"><span>Candidate throughput change, mean of case percentages vs low FIFO</span><b>{mean_delta:+.1f}%</b></div>
<div class="metric"><span>Cases with positive throughput change</span><b>{wins}/{len(deltas)}</b></div></div>
<section><h2>Measured throughput</h2>{chart}<p class="small">Requests per simulated cycle. Each group uses one input trace and one resource configuration for all three policies.</p></section>
<section><h2>Complete run table</h2><div class="scroll"><table><thead><tr><th>Dataset</th><th>Split</th><th>Profile</th><th>Policy</th><th>Reads</th><th>Cycles</th><th>Throughput</th><th>vs low FIFO</th><th>Wait p95</th><th>Issue use</th><th>Checks/read</th></tr></thead><tbody>{''.join(table_rows)}</tbody></table></div></section>
<section><h2>Interpretation boundary</h2><p>The inputs are deterministic SpMV vector-read proxies derived from pinned public Matrix Market matrices. They are not measured CPU, GPU or chiplet access traces. Cycle counts refer to the documented finite-queue model. Candidate checks per request count scheduler evaluations; they are not wall-clock execution cost or silicon area.</p>
<p>All requests are independent reads. The report includes ties and regressions. No hardware speedup or external adoption is inferred.</p><p class="small">Reproduce and verify with <code>python -m vectorbanklab benchmark --out runs/rebuild</code> and <code>python -m vectorbanklab verify --run-dir runs/rebuild</code>. Source IDs, hashes, configurations, all events and the verification result are in this run directory.</p></section>
</main></body></html>'''
    path = run_dir / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
