# VectorBankLab 0.4.0-research

A reproducible software-model study of SRAM bank mapping, prefix-selection costs and exact structural pruning, incorporating a modified MIT-licensed SCALE-Sim component.

The research protocol uses 28 public matrices (10 development, 18 test), 24 configurations and seven static mappings. At eight identical reuse epochs, the equal-test-matrix average for the charged guarded selector is -18.22%; the no-overhead reference is +1.67%. Negative values mean added model cost. These are software-model results, not hardware performance measurements.

## Run the research

Use Python 3.11 or 3.12. From the repository root on macOS/Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-scalesim.txt
.venv/bin/python tools/prepare_public_data.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python research/verify.py
.venv/bin/python -m vectorbanklab.research --out runs/research-001
.venv/bin/python -m vectorbanklab.research --out runs/research-001 --verify
```

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and use `.\.venv\Scripts\python.exe` in place of `.venv/bin/python`. The first output directory must be empty or absent; replay uses the same generated directory.

The public snapshot omits original matrix archives because public access does not establish a uniform redistribution licence. The preparation script retrieves inputs from their recorded public source URLs and checks the pinned SHA-256 hashes before use. Downloading inputs requires network access; later experiments can run offline.

## Results and provenance

Saved research evidence is in `research/结果`. `research/build_report.py` reproduces a historical report, not the current delivery layout. The original private development history and platform logs remain archived privately. This repository starts from an imported source snapshot; its initial public commit date is not the beginning of development and is not evidence of any individual's authorship. Historical Windows/Linux checks do not certify this new public packaging or downloader.

Core implementation SHA-256: `c87f6e9d3575e542a9fe657607c7b4df90f0e154f60b54fb415d01b631831b67` (`vectorbanklab/research.py`). See `PROVENANCE.json`, `NOTICE.md` and the retained upstream modification records. No registration, adoption or hardware validation is claimed.

## Rights

The SCALE-Sim source and patch are identified in `vendor/scalesim_v3/MODIFICATIONS.md`; the original MIT notice is retained. Project-specific additions have no general reuse licence granted by this publication. Dataset terms remain separate. See `LICENSE` and `NOTICE.md`.


## Published archive and citation

Version DOI: https://doi.org/10.5281/zenodo.24747435

The R005 archive contains the reviewed source ZIP at commit 27b38c63af1c6c158abc65fcfb55c61564b8f746, technical documents, saved experiment results and demonstration. Raw matrix archives are omitted; use the pinned-source downloader as described above. Later delivery document revisions do not replace this fixed archive.

Du, H. (2026). VectorBankLab: SRAM Bank Mapping Cost Boundaries and Exact Pruning (Version 0.4.0-research) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.24747435
