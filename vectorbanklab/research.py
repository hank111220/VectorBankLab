"""Prefix-only static bank selection with explicit analytical cost accounting."""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path

import numpy as np

from .data import read_matrix, sha256

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / 'research'
POLICIES = ('original', 'xor0', 'xor1', 'xor2', 'xor3', 'lowbits', 'lowbits_xor')


def bank_ids(addresses, banks, line_elements, policy):
    if banks not in (4, 8) or line_elements not in (16, 32):
        raise ValueError('Unsupported bank or line configuration')
    a = np.asarray(addresses, dtype=np.int64)
    if np.any(a < 0):
        raise ValueError('Negative address')
    line, col = a // line_elements, a % line_elements
    base = col // (line_elements // banks)
    if policy == 'original':
        return base
    if policy.startswith('xor') and policy in POLICIES:
        return base ^ ((line >> int(policy[-1])) & (banks - 1))
    if policy == 'lowbits':
        return col % banks
    if policy == 'lowbits_xor':
        return (col % banks) ^ (line & (banks - 1))
    raise ValueError(f'Unknown policy: {policy}')


def batch_cycles(addresses, banks, line_elements, width, ports, policy):
    """Vectorized distinct-line-per-bank demand; padding is never a read."""
    if width not in (2, 4, 8) or ports not in (1, 2):
        raise ValueError('Unsupported width or ports')
    a = np.asarray(addresses, dtype=np.int64)
    if a.ndim != 1 or not len(a):
        raise ValueError('Expected a nonempty one-dimensional trace')
    ids = bank_ids(a, banks, line_elements, policy)
    n = (len(a) + width - 1) // width
    lines = np.full(n * width, -1, dtype=np.int64)
    bank = np.full(n * width, -1, dtype=np.int64)
    lines[:len(a)] = a // line_elements
    bank[:len(a)] = ids
    lines, bank = lines.reshape(n, width), bank.reshape(n, width)
    fresh = bank >= 0
    for j in range(1, width):
        duplicate = ((lines[:, :j] == lines[:, j:j+1]) &
                     (bank[:, :j] == bank[:, j:j+1])).any(axis=1)
        fresh[:, j] &= ~duplicate
    maximum = np.zeros(n, dtype=np.int64)
    for b in range(banks):
        maximum = np.maximum(maximum, ((bank == b) & fresh).sum(axis=1))
    return np.maximum(1, (maximum + ports - 1) // ports)


def scalar_cycles(addresses, banks, line_elements, width, ports, policy):
    """Slow set-based oracle for vectorization checks, not hardware validation."""
    out = []
    for start in range(0, len(addresses), width):
        demand = [set() for _ in range(banks)]
        for a in addresses[start:start+width]:
            line, col = divmod(int(a), line_elements)
            if policy == 'original': b = col // (line_elements // banks)
            elif policy.startswith('xor') and policy in POLICIES:
                b = (col // (line_elements // banks)) ^ ((line >> int(policy[-1])) & (banks-1))
            elif policy == 'lowbits': b = col % banks
            elif policy == 'lowbits_xor': b = (col % banks) ^ (line & (banks-1))
            else: raise ValueError(policy)
            demand[b].add(line)
        out.append(max(1, math.ceil(max(map(len, demand)) / ports)))
    return np.asarray(out)


def eligible_batches(addresses, line_elements, width, ports):
    """A batch with no more distinct lines than ports is conflict-free for every map."""
    a = np.asarray(addresses, dtype=np.int64)
    n = math.ceil(len(a) / width)
    lines = np.full(n * width, -1, dtype=np.int64)
    lines[:len(a)] = a // line_elements
    lines = lines.reshape(n, width)
    fresh = lines >= 0
    for j in range(1, width):
        fresh[:, j] &= ~(lines[:, :j] == lines[:, j:j+1]).any(axis=1)
    return fresh.sum(axis=1) > ports


def pruned_all_policies(addresses, banks, line_elements, width, ports):
    """Exact structural pruning shared across mappings; no approximate sampling."""
    a = np.asarray(addresses, dtype=np.int64)
    if a.ndim != 1 or not len(a) or np.any(a < 0):
        raise ValueError('Expected a nonempty nonnegative address trace')
    if banks not in (4, 8) or line_elements not in (16, 32) or width not in (2, 4, 8) or ports not in (1, 2):
        raise ValueError('Unsupported model configuration')
    eligible = eligible_batches(a, line_elements, width, ports)
    result = np.ones((len(POLICIES), len(eligible)), dtype=np.int64)
    if eligible.any():
        padded = np.full(len(eligible)*width, -1, dtype=np.int64)
        padded[:len(a)] = a
        selected = padded.reshape(-1,width)[eligible].reshape(-1)
        selected = selected[selected >= 0]
        for i, policy in enumerate(POLICIES):
            result[i, eligible] = batch_cycles(selected,banks,line_elements,width,ports,policy)
    return result


def select_prefix(costs, cut, columns, fraction_cost=1):
    """Choose using prefix only; a two-part guard tests consistency within prefix."""
    n = costs.shape[1]
    if not 2 <= cut < n:
        raise ValueError('Prefix must leave at least one evaluation batch')
    middle = cut // 2
    first = costs[:, :middle].sum(axis=1)
    second = costs[:, middle:cut].sum(axis=1)
    naive = int(np.argmin(first + second))
    candidate = int(np.argmin(first))
    # All seven candidates are inspected once per profiling batch in this cost model.
    profile = math.ceil(cut * costs.shape[0] * fraction_cost)
    migration = math.ceil(columns / 16)
    # Charge selection even if the selector falls back. This guard is heuristic.
    stable = (first[0] > first[candidate]) and (second[0] > second[candidate])
    predicted_saving = (second[0] - second[candidate]) * (n-cut) / max(1, cut-middle)
    guarded = candidate if stable and predicted_saving > migration else 0
    return naive, guarded, profile, migration


def configs(protocol):
    return [dict(zip(('banks', 'line_elements', 'width', 'ports'), values))
            for values in itertools.product(*(protocol[k] for k in ('banks', 'line_elements', 'width', 'ports')))]


def run(out: Path):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError('Use a new empty output folder')
    protocol = json.loads((RESEARCH / 'protocol.json').read_text())
    cat = json.loads((RESEARCH / 'catalog.json').read_text())
    if cat['protocol_sha256'] != sha256(RESEARCH / 'protocol.json'):
        raise ValueError('Protocol hash differs from input catalog')
    traces, metadata = {}, []
    for item in cat['datasets']:
        path = RESEARCH / 'data' / (item['name'] + '.mtx.gz')
        if sha256(path) != item['sha256']:
            raise ValueError('Public source hash mismatch: ' + item['name'])
        rows, cols, entries = read_matrix(path)
        addresses = np.asarray([e[1] for e in entries], dtype=np.int64)
        traces[item['name']] = addresses
        metadata.append({**item, 'rows': rows, 'columns': cols, 'reads': len(entries),
                         'address_sequence_sha256': hashlib.sha256(addresses.astype('<i8').tobytes()).hexdigest()})
    records = []
    checks = 0
    for config in configs(protocol):
        costs = {name: pruned_all_policies(a, **config)
                 for name, a in traces.items()}
        # Tune fixed baseline using development only; normalize total service, not conflict-only ratios.
        dev = [m['name'] for m in metadata if m['split'] == 'development']
        scores = np.mean([costs[n].sum(axis=1) / costs[n][0].sum() for n in dev], axis=0)
        fixed = int(np.argmin(scores))
        for m in metadata:
            name = m['name']; c = costs[name]
            for policy in POLICIES:
                small = traces[name][:257]
                assert np.array_equal(batch_cycles(small, **config, policy=policy),
                                      scalar_cycles(small, **config, policy=policy))
                checks += 1
            for fraction in [protocol['prefix_fraction']] + protocol['prefix_sensitivity']:
                cut = max(2, min(c.shape[1]-1, math.ceil(c.shape[1]*fraction)))
                naive, guarded, profile, migration = select_prefix(c, cut, m['columns'])
                # Offline lower bound observes the full trace and is explicitly nondeployable.
                oracle = int(np.argmin(c.sum(axis=1)))
                for epochs in protocol['reuse_epochs']:
                    full = c.sum(axis=1) * epochs
                    baseline = int(full[0])
                    def adaptive(which, charge=True):
                        return int(c[0,:cut].sum() + c[which,cut:].sum() +
                                   (epochs-1)*c[which].sum() +
                                   ((profile + (migration if which else 0)) if charge else 0))
                    totals = {p: int(full[i]) for i,p in enumerate(POLICIES)}
                    totals.update(global_fixed=int(full[fixed]), prefix_naive=adaptive(naive),
                                  prefix_guarded=adaptive(guarded),
                                  no_overhead=adaptive(guarded, False),
                                  offline_oracle=int(full[oracle]))
                    for method, total in totals.items():
                        records.append({'dataset': name, 'family': m['family'], 'split': m['split'],
                                        **config, 'prefix_fraction': fraction, 'epochs': epochs,
                                        'method': method, 'service_cycles': total, 'baseline_cycles': baseline,
                                        'reduction': (baseline-total)/baseline,
                                        'selected_mapping': POLICIES[guarded] if method in ('prefix_guarded','no_overhead') else
                                            POLICIES[naive] if method=='prefix_naive' else
                                            POLICIES[fixed] if method=='global_fixed' else
                                            POLICIES[oracle] if method=='offline_oracle' else method,
                                        'profile_cycles': profile if method.startswith('prefix_') else 0,
                                        'migration_cycles': migration if method.startswith('prefix_') and
                                            (guarded if method=='prefix_guarded' else naive) else 0})
        print('Finished configuration', config, flush=True)
    out.mkdir(parents=True, exist_ok=True)
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n');w.writeheader();w.writerows(records)
    summary = summarize(records, protocol)
    provenance = {'version': protocol['version'], 'protocol': protocol, 'inputs': metadata,
                  'scalar_vector_checks': checks, 'upstream_crosscheck': 'separate verification.json',
                  'source_sha256': sha256(Path(__file__)), 'summary': summary}
    (out/'results.json').write_text(json.dumps(provenance,indent=2,sort_keys=True)+'\n', encoding='utf-8', newline='\n')
    manifest = {p.name: sha256(p) for p in (out/'results.csv',out/'results.json')}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n', encoding='utf-8', newline='\n')
    return provenance


def summarize(records, protocol):
    result = []
    for epochs in protocol['reuse_epochs']:
        for method in [*POLICIES, 'global_fixed','prefix_naive','prefix_guarded','no_overhead','offline_oracle']:
            selected = [r for r in records if r['split']=='test' and r['epochs']==epochs and
                        r['prefix_fraction']==protocol['prefix_fraction'] and r['method']==method]
            names=sorted({r['dataset'] for r in selected})
            values=np.array([np.mean([r['reduction'] for r in selected if r['dataset']==n]) for n in names])
            rng=np.random.default_rng(protocol['bootstrap_seed'])
            boot=values[rng.integers(0,len(values),(protocol['bootstrap_resamples'],len(values)))].mean(axis=1)
            result.append({'epochs':epochs,'method':method,'matrices':len(values),
                           'mean_reduction':float(values.mean()),'median_reduction':float(np.median(values)),
                           'matrix_cluster_bootstrap_95':np.quantile(boot,[.025,.975]).tolist(),
                           'winning_matrices':int((values>0).sum()),'regressing_matrices':int((values<0).sum()),
                           'worst_matrix_reduction':float(values.min())})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    if args.verify:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'replay'; run(target)
            for name in ('results.csv','results.json'):
                if (args.out/name).read_bytes() != (target/name).read_bytes():
                    raise SystemExit('FAIL replay: '+name)
        for name,digest in json.loads((args.out/'manifest.json').read_text()).items():
            if sha256(args.out/name)!=digest: raise SystemExit('FAIL hash: '+name)
        print('PASS: exact research replay and hashes')
    else:
        value=run(args.out)
        print(json.dumps([r for r in value['summary'] if r['epochs']==8],indent=2))


if __name__ == '__main__': main()
