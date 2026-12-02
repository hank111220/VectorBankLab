# Local changes to SCALE-Sim v3

Only `scalesim/memory/read_buffer.py` is changed in the vendored source. The unified diff is `vectorbanklab.patch` against the pinned upstream file.

- Uses a sorted buffer set for deterministic position lookup in the layout path. Upstream obtains a position from a set, whose iteration order is not a layout contract; both local mappings use the same sorted rule.
- Adds an opt-in `line_xor` bank mapping that XORs the original bank index with selected line-index bits. `original` remains the default. Both operate within the upstream layout-enabled read buffer's bank-conflict model.
- Uses NumPy scalar reduction for the prefetch completion time to avoid deprecated array-to-scalar conversion.
- Adds opt-in per-batch distinct line counts by bank and the associated extra conflict cycles. The existing upstream service and prefetch flow remains in use.

The extension is an experimental software model, not a demonstrated improvement, hardware implementation, or claim of inventing XOR mapping. The upstream license remains applicable to its code. The `VectorBankLab` trace adapter and comparison harness are separate project files.
