"""Behavioral checks for the SCALE-Sim-derived SRAM study."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from vectorbanklab.data import load_trace, prepare, sha256
from vectorbanklab.scalesim_study import oracle_records, run_buffer, run_study, verify_study

AVAILABLE = bool(importlib.util.find_spec('numpy') and importlib.util.find_spec('tqdm'))


@unittest.skipUnless(AVAILABLE, 'install requirements-scalesim.txt for the upstream-based study')
class ScaleSimStudyTests(unittest.TestCase):
    def trace(self, folder):
        path = Path(folder) / 'trace.csv'
        metadata = prepare('bcsstk01', path)
        return load_trace(path), metadata['columns']

    def test_public_trace_through_upstream_buffer_and_oracle(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace, columns = self.trace(tmp)
            baseline = run_buffer(trace, columns, 'original')
            xor = run_buffer(trace, columns, 'line_xor', 1)
            self.assertEqual((baseline['requests'], baseline['batches']), (400, 200))
            self.assertEqual(baseline['batch_records'], oracle_records(trace, 'original', 0))
            self.assertEqual(xor['batch_records'], oracle_records(trace, 'line_xor', 1))
            self.assertNotEqual(baseline['batch_records'], xor['batch_records'])

    def test_oracle_known_collisions(self):
        requests = [{'address': address} for address in (0, 16, 0, 1)]
        original = oracle_records(requests, 'original', 0)
        shifted = oracle_records(requests, 'line_xor', 0)
        self.assertEqual([r['extra_cycles'] for r in original], [1, 0])
        self.assertEqual([r['extra_cycles'] for r in shifted], [0, 0])
        self.assertEqual([r['completion_cycle'] for r in original], [2, 3])

    def test_public_study_replays_and_detects_rehashed_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'study'
            value = run_study(out)
            self.assertEqual(len(value['results']), 14)
            self.assertEqual(set(value['development_datasets']) & set(value['test_datasets']), set())
            self.assertEqual(verify_study(out)['status'], 'PASS')
            target = out / 'summary.csv'
            target.write_text(target.read_text(encoding='utf-8').replace('original', 'forged', 1), encoding='utf-8')
            path = out / 'manifest.json'
            manifest = json.loads(path.read_text(encoding='utf-8'))
            manifest['summary.csv'] = sha256(target)
            path.write_text(json.dumps(manifest), encoding='utf-8')
            self.assertIn('Replay mismatch: summary.csv', verify_study(out)['errors'])

    def test_invalid_mapping_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace, columns = self.trace(tmp)
            with self.assertRaises(ValueError):
                run_buffer(trace, columns, 'other')
            with self.assertRaises(ValueError):
                run_buffer(trace, columns, 'line_xor', -1)


if __name__ == '__main__':
    unittest.main()
