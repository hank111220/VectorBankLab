# Design-space exploration (version 0.2.0)

The exploration extends the fixed 0.1.0 experiment without changing its saved data or white-paper results. It combines two bank mappings (low-bit and shifted XOR) with two schedulers (FIFO and bounded-window pressure selection). `xor_window` is the fourth combination. All four combinations use identical arrivals and resource parameters within a comparison.

Run from the project root with Python 3.11 or newer:

```text
python -m vectorbanklab explore --plan configs/exploration.json --out runs/exploration
python -m vectorbanklab verify-explore --run-dir runs/exploration
```

The destination must be new or empty. The plan specifies bank resources, offered arrival rate, candidate window sizes, age guards and XOR shifts. The shipped plan generates 15 distinct policy/configuration candidates and evaluates each on BCSSTK01 and WEST0067. For each candidate, the score is the equally weighted arithmetic mean of its per-dataset throughput ratio against low-bit FIFO. It is eligible only if its largest p95-wait ratio and largest checks-per-request across the two development datasets stay within the plan's limits. A zero baseline p95 is replaced by one cycle in the ratio denominator. Ties are broken by worst p95 ratio, worst checks per request, then candidate identifier. Only development rows enter selection.

After selection, the exact selected configuration is evaluated in all four mapping/scheduler combinations on BCSSTK05, NNC261 and WEST0381. Those three matrices were already reported in the 0.1.0 white paper; they are held out from this program's selection step but are not newly unseen independent samples. The factorial table compares mappings and schedulers at this one selected configuration, rather than tuning each combination on test data. Differences describe these derived traces and this software model only.

Each run also reports an optimistic analytical makespan lower bound. It is the maximum of: the issue-width bound, the most heavily occupied bank's serialized service time, and the final offered arrival plus service latency. It assumes ideal scheduling and ignores queue restrictions; the ratio to the bound is not a hardware efficiency measurement.

`results.json` stores the plan, pinned input metadata, all candidate specifications, development rows, selection ranking and held-out results. `results.csv` gives a compact comparison table. `manifest.json` hashes both files. `verify-explore` regenerates every trace from the pinned sources and reruns the entire experiment, then compares the resulting JSON and CSV byte for byte. Replay detects accidental change and inconsistent artifacts; it is not independent physical validation, and it does not authenticate a jointly modified plan and manifest.

The checked example is `evidence/exploration-0.2.0/`. With the supplied plan, it selects `low_window-w8-g16-x3`; 13 of the 15 candidates satisfy the constraints. The 42-page white paper describes the earlier fixed 0.1.0 suite. This document and the exploration evidence describe the added 0.2.0 capabilities.
