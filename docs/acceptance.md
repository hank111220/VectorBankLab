# Internal engineer acceptance: 0.3.0

Extract the package into a writable directory. Use Python 3.11 or 3.12, create a virtual environment and install `requirements-scalesim.txt`. Installation needs a package index or compatible local wheels; the subsequent experiment uses the bundled public inputs.

| Check | Command or evidence | Expected outcome |
| --- | --- | --- |
| Inputs | `python -m vectorbanklab doctor` | PASS; five pinned inputs |
| Tests | `python -m unittest discover -s tests -v` | 19 tests pass, including SCALE-Sim tests; none skipped |
| Adapted upstream study | `python -m vectorbanklab scalesim --out runs/scalesim-001` | PASS; 14 runs; selected shift 1 |
| Study replay | `python -m vectorbanklab verify-scalesim --run-dir runs/scalesim-001` | PASS, zero errors |
| Source origin | `vendor/scalesim_v3/UPSTREAM.md`, `LICENSE`, `vectorbanklab.patch` | Upstream revision and MIT notice present; review actual modifications |
| Results | `runs/scalesim-001/summary.csv`, `results.json` | Development selection and all three test pairs present |
| Platform | CI and clean extraction | Record actual platform and result for this revision |

The results are software-model outputs. The historical 0.1.0 demo and white-paper appendix refer to a different model. An engineer should fill in their own name, date, platform and observed outcome after performing the checks; a prepared template is not a completed sign-off.
