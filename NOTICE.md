# Data and upstream notices

## Pinned public evaluation inputs

The public snapshot does not redistribute the original Matrix Market archives. Five legacy inputs and 28 research inputs can be retrieved from their recorded source URLs with the included preparation script. Their SHA-256 hashes and individual source URLs are in `data/catalog.json`. They come from the NIST Matrix Market presentation of the Harwell-Boeing Sparse Matrix Collection. Matrix Market identifies the underlying collection and each matrix's contributor. VectorBankLab makes no assertion that all matrices have a common open-source license. The project code's `LICENSE` does not apply to these inputs.

| Dataset | NIST page | Use |
| --- | --- | --- |
| BCSSTK01 | https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/bcsstruc1/bcsstk01.html | Development |
| WEST0067 | https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/chemwest/west0067.html | Development |
| BCSSTK05 | https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/bcsstruc1/bcsstk05.html | Held-out test |
| WEST0381 | https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/chemwest/west0381.html | Held-out test |
| NNC261 | https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/nucl/nnc261.html | Held-out test |

The public files are numerical matrices. VectorBankLab's sorted SpMV vector-read conversion is documented in `vectorbanklab/data.py`; these are proxy accesses and not measurements of the applications from which the matrices originated.

## Engineering references

| Project | Pinned revision | Relevant reference | Boundary |
| --- | --- | --- | --- |
| [Ara](https://github.com/pulp-platform/ara) | `34bd3bc152421b4601a7bf3d6e8e91ffb545c99e` | Banked vector-register-file architecture and lane request flow | Architectural context only; no RTL or code copied |
| [Ramulator 2](https://github.com/CMU-SAFARI/ramulator2) | `c6c7a5de0cef35935d6fad7369e6271406798865` | Separate scheduling interface and ready/age based candidate selection | Simulator architecture reference only; no code copied or linked |

The original private preparation retains reviewed upstream metadata for provenance. It is not part of this public snapshot. Ara's root license is Solderpad Hardware License v0.51; Ramulator 2's root license is MIT. Each upstream project controls the licensing of its own files. The historical 0.1.0 VectorBankLab simulator was independently implemented; the current 0.3.0 adaptation incorporates SCALE-Sim source as described below.

## Incorporated upstream source in 0.3.0

The current package includes the Python source subtree of [SCALE-Sim v3](https://github.com/scalesim-project/scale-sim-v3) at commit `f79d7bc39a80a21fc35bc667967b76a15b311f49`. Its original copyright notice and MIT license are retained in `vendor/scalesim_v3/LICENSE`. The modified `scalesim/memory/read_buffer.py` and the exact patch are identified in `vendor/scalesim_v3/MODIFICATIONS.md` and `vendor/scalesim_v3/vectorbanklab.patch`. Upstream source is subject to its MIT terms; the project-specific license notice does not replace those terms.

The Ara and Ramulator entries above remain contextual references. The prior 0.1.0 independent simulation is retained as historical evidence; the 0.3.0 study uses the modified SCALE-Sim read-buffer component.
