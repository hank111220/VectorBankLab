# Implementation and metric definitions

## Evaluation question

The evaluator asks how a low-bit FIFO baseline, a shifted-XOR FIFO baseline and a bounded bank-aware scheduler behave on the same derived vector-read sequences. It does not model a full processor. The two FIFO policies also change bank mapping, while the candidate keeps the low-bit mapping and changes issue order. The comparison reports whole-policy behavior; it cannot isolate mapping and scheduling effects into separate causal estimates.

## Input and data split

`data/catalog.json` pins five Matrix Market gzip files by SHA-256. The parser accepts real coordinate matrices in general or symmetric form, checks dimensions and finite values, expands symmetric off-diagonal entries and sorts `(row, column)`. Each nonzero yields one request for `x[column]`. The request address is the zero-based column. The coefficient travels with the read to support an exact-decimal semantic digest. The vector element is a deterministic decimal function of the column; this is an oracle, not an empirical workload value.

The fixed suite offers two requests each cycle, `arrival=floor(request_id/2)`. Development matrices are BCSSTK01 and WEST0067. BCSSTK05, WEST0381 and NNC261 are held out for final reporting. The matrices differ in discipline, size and sparsity, but this sample does not represent all hardware traffic.

## Resource model

Time is an integer cycle. Each bank has one port. Issuing a read at cycle `t` occupies that bank until `t + bank_latency`; completion occurs at that latter cycle. At most `issue_width` reads issue in a cycle. A finite waiting queue admits offered requests in original order when capacity is available. An offered request can remain upstream; `arrival`, `admitted`, `issue` and `complete` are recorded for every request.

Low-bit mapping uses `address & (banks - 1)` for a power-of-two bank count. XOR mapping uses `(address ^ (address >> xor_shift)) & (banks - 1)`. FIFO issues only the queue head when its bank is available. The candidate scans at most `window` oldest waiting requests, identifies currently free banks, favors the bank with the greatest frequency in the scanned window, then breaks ties by original request ID. When the oldest offered request has waited at least `age_guard` cycles, the candidate considers only that head until it can issue. Only independent reads enter this model, so bypass never changes a declared dependency.

The default `base` profile has eight banks, width two, latency two, queue capacity 32, window eight, age guard 16. The `constrained` profile has four banks, width two, latency three, queue capacity 16, window eight, age guard 24. `xor_shift=3` in both. All three policies share the profile's resources and exact input file.

## Metrics and checks

Makespan is `max(complete) - first arrival`. Throughput is completed read count divided by makespan, in reads per simulated cycle. Offered wait is `issue - arrival`. Reported p50 and p95 use nearest-rank percentiles; maximum wait is also retained. Upstream wait is `admitted - arrival`; queue wait is `issue - admitted`. Issue-slot use is `reads / (makespan × issue_width)`. Bank occupancy is `reads × bank_latency / (makespan × banks)`.

Candidate checks count examined entries during each selection attempt, including attempts that cannot issue. Checks per read is the total divided by completed reads. This is an algorithmic work proxy and excludes actual Python runtime, RTL timing, area and energy. `bypasses` counts selected queue indices above zero. A guard stall counts an issue attempt in which only the oldest request was eligible and its bank was unavailable.

Verification checks every ID exactly once, all input fields unchanged, arrival/admission/issue order, fixed latency, bank mapping, no overlapping use of any bank port, issue-width compliance, and an exact-decimal read-value digest. Manifest schema 2 hashes the input traces, metadata, per-run CSV/JSON files and top-level `summary.csv`. The verifier also replays all thirty runs, compares complete events, cycle rows and model-derived metrics, and reconciles each top-level summary row with its run JSON. Replay uses the shipped simulator, so it checks internal consistency rather than independent model fidelity. These checks do not validate the model against physical hardware or authenticate a manifest that was changed together with its payload.

## Reproducibility boundary

The bundled files and standard-library Python code run offline. Input hashes are in `data/catalog.json`; `manifest.json` pins each generated artifact. The report uses `summary.csv` from the same run. A clean run is required because `benchmark` refuses a nonempty destination. GitHub Actions defines identical commands for Windows, macOS and Ubuntu. Platform success is reported only after those jobs actually finish.

## Version 0.2.0 extension

The fixed comparison above remains the 0.1.0 white-paper experiment. Version 0.2.0 adds the missing XOR-plus-window combination and a development-only parameter search, held-out factorial evaluation, analytical lower bound, replay and queue-capacity invariants. See [Design-space exploration](exploration.md) for the selection rule, exact experiment and limitations.
