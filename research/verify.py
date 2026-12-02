"""Behavioral verification against the SCALE-Sim-derived service path."""
import contextlib
import importlib.util
import io
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'vendor/scalesim_v3'))
from scalesim.memory.read_port import read_port
from vectorbanklab.research import POLICIES, batch_cycles, scalar_cycles, select_prefix, configs
from vectorbanklab.data import read_matrix, sha256


def upstream(a, columns, config, policy):
    path=ROOT/'research/upstream_extension/read_buffer.py'
    spec=importlib.util.spec_from_file_location('vbl_research_read_buffer',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    width=config['width']; line=config['line_elements'];banks=config['banks'];ports=config['ports']
    mapping='line_xor' if policy.startswith('xor') else policy
    shift=int(policy[-1]) if policy.startswith('xor') else 0
    buffer=module.read_buffer();backing=read_port();backing.set_params(1)
    buffer.set_params(backing,total_size_bytes=math.ceil((columns+line)/.9)+line,
        word_size=1,active_buf_frac=.9,hit_latency=1,backing_buf_bw=line,
        num_bank=banks,num_port=ports,enable_layout_evaluation=True,
        bank_mapping=mapping,bank_xor_shift=shift,collect_bank_stats=True)
    buffer.set_fetch_matrix(np.arange(columns,dtype=np.int64).reshape(1,-1))
    count=0;original=buffer.new_prefetch
    def prefetch():
        nonlocal count
        count+=1
        return original()
    buffer.new_prefetch=prefetch
    n=math.ceil(len(a)/width);demands=np.full((n,width),-1,dtype=np.int64)
    demands.flat[:len(a)]=a
    served=buffer.service_reads(demands,np.arange(n,dtype=np.int64).reshape(-1,1))
    assert count==0,'Unexpected demand-time miss'
    costs=batch_cycles(a,**config,policy=policy)
    assert [x['extra_cycles'] for x in buffer.bank_batch_stats]==(costs-1).tolist()
    assert np.array_equal(np.asarray(served).reshape(-1),np.arange(n)+1+np.cumsum(costs-1))


def main():
    protocol=json.loads((ROOT/'research/protocol.json').read_text())
    checked=0
    rng=np.random.default_rng(20261111)
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        for config in configs(protocol):
            # Public input prefix and deterministic random fixtures test different patterns.
            _,columns,entries=read_matrix(ROOT/'research/data/nos3.mtx.gz')
            samples=[np.array([e[1] for e in entries[:129]]),rng.integers(0,columns,129),np.zeros(17,dtype=np.int64)]
            for a,policy in itertools.product(samples,POLICIES):
                assert np.array_equal(batch_cycles(a,**config,policy=policy),scalar_cycles(a,**config,policy=policy))
                upstream(a,columns,config,policy);checked+=1
    # Exhaustive pairs: exact collision characterization for all 64 x 64 addresses.
    for policy in POLICIES:
        a=np.array(list(itertools.chain.from_iterable(itertools.product(range(64),repeat=2))))
        assert np.array_equal(batch_cycles(a,4,16,2,1,policy),scalar_cycles(a,4,16,2,1,policy))
    prefix=np.array([[2,2,2,2,2,2],[1,1,1,1,9,9]])
    changed=prefix.copy();changed[:,4:]=[[1000,1000],[0,0]]
    assert select_prefix(prefix,4,64)==select_prefix(changed,4,64),'Suffix leaked into selection'
    # Profiling remains charged when a selector falls back.
    _,guard,profile,_=select_prefix(np.ones((7,12),dtype=int),3,64)
    assert guard==0 and profile==21
    value={'status':'PASS','source':Path(__file__).resolve().relative_to(ROOT).as_posix(),
           'upstream_comparisons':checked,'exhaustive_pairs_per_mapping':4096,
           'mappings':len(POLICIES),'suffix_invariance':'PASS','fallback_cost':'PASS',
           'research_source_sha256':sha256(ROOT/'vectorbanklab/research.py'),
           'upstream_derivative_sha256':sha256(ROOT/'research/upstream_extension/read_buffer.py'),
           'scope':'resident buffer semantics only; no hardware or full accelerator validation'}
    target=ROOT/'research/结果/verification.json'
    target.parent.mkdir(exist_ok=True);target.write_text(json.dumps(value,indent=2)+'\n', encoding='utf-8', newline='\n')
    print(json.dumps(value,indent=2))


if __name__=='__main__':main()
