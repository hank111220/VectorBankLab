# SCALE-Sim-derived SRAM study

## Provenance and modified source

The upstream source is SCALE-Sim v3 at commit `f79d7bc39a80a21fc35bc667967b76a15b311f49` (https://github.com/scalesim-project/scale-sim-v3). The vendored `scalesim/` directory comes from that commit; its original copyright and MIT license are in `vendor/scalesim_v3/LICENSE`. We modified `scalesim/memory/read_buffer.py` directly. `vendor/scalesim_v3/vectorbanklab.patch` records the complete changes against the pinned upstream file. The other vendored Python files remain as supplied by upstream.

The modifications make the layout-path set lookup deterministic, add an opt-in line-index XOR bank mapping, make bank-demand logging opt-in, and replace one deprecated NumPy scalar conversion. The default mapping remains `original`. The upstream buffer's request servicing, prefetch machinery and bank-conflict calculation are used by the study. This is a component-level adaptation, not a claim that the full upstream accelerator pipeline or a physical chip was validated.

## Input and experiment

The input catalog pins five public NIST Matrix Market matrices. The adapter expands the source entries and converts each nonzero into one independent read of its column index. Each cycle offers up to two reads in source-derived order. For this study, the vector elements are resident in the active buffer; capacity is chosen to avoid demand-time buffer misses. This isolates the on-chip read and conflict path. The settings are four banks, one port per bank, a backing width of 16 elements, one-cycle hit latency and one element per modeled address. These values are software settings, not chip specifications.

Within each batch, upstream maps a buffer position to a bank and counts distinct buffer lines in each bank. With one port, the maximum distinct-line demand determines added conflict cycles. The `original` mapping uses the upstream position-based grouping after the deterministic lookup change. The candidate XORs that bank index with bits of the buffer line index. It changes bank assignment only; each comparison uses identical requests and resources. Request values are not a model of a complete computation.

The predeclared search evaluates XOR shifts 0, 1 and 2 on BCSSTK01 and WEST0067. The score is the arithmetic mean of the candidate-to-baseline extra-conflict-cycle ratio for these two matrices, using `max(1, baseline)` as the denominator. The lowest score wins, with the smaller shift breaking ties. The three test matrices use that one selected shift. They have been seen in prior work and should not be described as new independent validation.

## Results and validation

`evidence/scalesim-0.3.0/summary.csv` contains 14 runs. The selected shift is 1. In BCSSTK05 the extra conflict cycles change from 34 to 54; in NNC261 from 73 to 66; and in WEST0381 from 131 to 169. These outcomes include two regressions and one improvement under this setup. They are not an estimate of application speed or hardware performance.

`results.json` contains source and input hashes, selection scores and per-batch bank demand. An independent closed-form oracle computes each expected batch assignment and completion time from the resident-vector layout and checks the upstream-derived output. `verify-scalesim` regenerates the public traces and replays all runs, compares result and summary files, and checks their manifest hashes. Replay is not a second full simulator; the closed-form oracle covers only this declared fixed setup. Neither check establishes physical-model fidelity or proves novelty.

## Run and inspect

Install `requirements-scalesim.txt` in a Python 3.11 or 3.12 virtual environment, then run `python -m vectorbanklab scalesim --out runs/scalesim-001` followed by `python -m vectorbanklab verify-scalesim --run-dir runs/scalesim-001`. The path must be new or empty. Dependency installation needs network access or local wheels; the subsequent study uses bundled inputs offline.
