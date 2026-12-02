"""Check exact structural pruning and measure evaluator runtime on public inputs."""
import gc
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from vectorbanklab.research import POLICIES,batch_cycles,pruned_all_policies,eligible_batches,configs
from vectorbanklab.data import read_matrix,sha256

protocol=json.loads((ROOT/'research/protocol.json').read_text())
cat=json.loads((ROOT/'research/catalog.json').read_text())
tasks=[];checks=0;total=0;eligible_count=0
for item in cat['datasets']:
    _,_,entries=read_matrix(ROOT/'research/data'/f"{item['name']}.mtx.gz")
    a=np.array([e[1] for e in entries])
    for config in configs(protocol):
        tasks.append((a,config))
        expected=np.stack([batch_cycles(a,**config,policy=p) for p in POLICIES])
        actual=pruned_all_policies(a,**config)
        assert np.array_equal(expected,actual)
        mask=eligible_batches(a,config['line_elements'],config['width'],config['ports'])
        eligible_count+=int(mask.sum());total+=len(mask);checks+=len(POLICIES)
# Alternate timing order to limit systematic warm-up and thermal bias.
times={'full':[],'pruned':[]}
for repetition in range(5):
    for method in (('full','pruned') if repetition%2==0 else ('pruned','full')):
        gc.collect();start=time.perf_counter()
        for a,config in tasks:
            if method=='full':np.stack([batch_cycles(a,**config,policy=p) for p in POLICIES])
            else:pruned_all_policies(a,**config)
        times[method].append(time.perf_counter()-start)
value={'status':'PASS','full_trace_mapping_comparisons':checks,'total_batches':total,
       'eligible_batches':eligible_count,'skipped_fraction':1-eligible_count/total,
       'times_seconds':times,'median_runtime_ratio_full_over_pruned':float(np.median(times['full'])/np.median(times['pruned'])),
       'platform':platform.platform(),'python':platform.python_version(),'numpy':np.__version__,
       'research_source_sha256':sha256(ROOT/'vectorbanklab/research.py'),
       'status_of_method':'Added after primary experiment; exact evaluator optimization, not additional blind performance validation',
       'scope':'Python evaluation runtime on this machine, not simulated device speedup'}
(ROOT/'research/结果/pruning.json').write_text(json.dumps(value,indent=2)+'\n', encoding='utf-8', newline='\n')
print(json.dumps(value,indent=2))
