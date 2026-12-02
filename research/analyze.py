"""Generate retrospective break-even and cost sensitivity diagnostics."""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from vectorbanklab.data import sha256

OUT=ROOT/'research/结果'
FIG=ROOT/'research/图表'
FIG.mkdir(exist_ok=True)
rows=list(csv.DictReader((OUT/'results.csv').open()))
for r in rows:
    for k in ('epochs','service_cycles','baseline_cycles','profile_cycles','migration_cycles','banks','line_elements','width','ports'):
        r[k]=int(r[k])
    for k in ('prefix_fraction','reduction'):r[k]=float(r[k])
test=[r for r in rows if r['split']=='test' and r['prefix_fraction']==.25]
summary=json.loads((OUT/'results.json').read_text())['summary']
plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False})
colors=['#0C635D','#C39443','#697D94']

def save(name):
    plt.tight_layout();plt.savefig(FIG/name,dpi=180,bbox_inches='tight');plt.close()

means=[r for r in summary if r['epochs']==8 and r['method']!='original']
fig,ax=plt.subplots(figsize=(8,4))
values=np.array([r['mean_reduction']*100 for r in means])
ci=np.array([r['matrix_cluster_bootstrap_95'] for r in means])*100
ax.barh([r['method'] for r in means],values,color=[colors[0] if v>=0 else colors[1] for v in values])
ax.errorbar(values,np.arange(len(means)),xerr=np.vstack((values-ci[:,0],ci[:,1]-values)),fmt='none',ecolor='#333333',capsize=3)
ax.axvline(0,color='black',lw=.6);ax.set_xlabel('Service-cycle reduction (%) at 8 reuse epochs')
save('固定基线与选择方法.png')

fig,ax=plt.subplots(figsize=(7,3.4))
for method,color in zip(('prefix_naive','prefix_guarded','no_overhead'),colors):
    d=[r for r in summary if r['method']==method]
    ax.plot([r['epochs'] for r in d],[r['mean_reduction']*100 for r in d],marker='o',label=method,color=color)
ax.set_xscale('log',base=2);ax.axhline(0,color='black',lw=.6)
ax.set_xlabel('Repeated identical trace epochs');ax.set_ylabel('Mean reduction (%)');ax.legend()
save('重复次数与成本.png')

names=sorted({r['dataset'] for r in test})
methods=('global_fixed','prefix_guarded','no_overhead','offline_oracle')
matrix=np.array([[np.mean([r['reduction'] for r in test if r['epochs']==8 and r['dataset']==n and r['method']==m])*100 for m in methods] for n in names])
fig,ax=plt.subplots(figsize=(7,6));im=ax.imshow(matrix,cmap='RdYlGn',vmin=-30,vmax=30,aspect='auto')
ax.set_yticks(range(len(names)),names);ax.set_xticks(range(4),methods,rotation=15)
for i in range(len(names)):
    for j in range(4):ax.text(j,i,f'{matrix[i,j]:.1f}',ha='center',va='center',fontsize=7)
fig.colorbar(im,ax=ax,label='Mean reduction (%) across configurations')
save('逐矩阵收益与退化.png')

breaks=[]
for n in names:
    group=[r for r in test if r['dataset']==n and r['method']=='prefix_guarded' and r['epochs']==1]
    for r in group:
        match=[x for x in test if x['dataset']==n and x['method']=='prefix_guarded' and x['epochs']==8 and all(x[k]==r[k] for k in ('banks','line_elements','width','ports'))][0]
        chosen=(match['service_cycles']-r['service_cycles'])//7
        base=r['baseline_cycles'];delta=base-chosen
        fixed=r['service_cycles']-chosen
        threshold=max(1,math.floor(fixed/delta)+1) if delta>0 else None
        breaks.append({k:r[k] for k in ('dataset','family','banks','line_elements','width','ports')} |
                      {'selected_mapping':r['selected_mapping'],'baseline_epoch_cycles':base,
                       'chosen_epoch_cycles':chosen,'fixed_profile_migration_prefix_cost':fixed,
                       'break_even_epochs':threshold,'interpretation':'retrospective; uses full-trace costs, not deployable prediction'})
with (OUT/'回本次数.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(breaks[0]),lineterminator='\n');w.writeheader();w.writerows(breaks)
finite=sorted(r['break_even_epochs'] for r in breaks if r['break_even_epochs'] is not None)
fig,ax=plt.subplots(figsize=(7,3))
ax.step(finite,np.arange(1,len(finite)+1)/len(breaks),where='post',color=colors[0])
ax.set_xscale('log');ax.set_xlabel('Retrospective break-even reuse epochs');ax.set_ylabel('Fraction of all test scenarios');ax.set_ylim(0,1)
save('回本次数分布.png')

sensitivity=[]
for rate in (1,4,16,64):
    for epochs in (1,8,32):
        selected=[r for r in test if r['method']=='prefix_guarded' and r['epochs']==epochs]
        by_matrix=defaultdict(list)
        for r in selected:
            cost=r['service_cycles']-r['profile_cycles']+math.ceil(r['profile_cycles']/rate)
            by_matrix[r['dataset']].append((r['baseline_cycles']-cost)/r['baseline_cycles'])
        sensitivity.append({'candidate_batches_per_cycle':rate,'epochs':epochs,
                            'mean_reduction':float(np.mean([np.mean(v) for v in by_matrix.values()])),
                            'status':'post-protocol cost counterfactual; same chosen mappings, no measured hardware throughput'})
fig,ax=plt.subplots(figsize=(7,3))
for epochs,color in zip((1,8,32),colors):
    d=[r for r in sensitivity if r['epochs']==epochs]
    ax.plot([r['candidate_batches_per_cycle'] for r in d],[r['mean_reduction']*100 for r in d],marker='o',label=f'{epochs} epochs',color=color)
ax.set_xscale('log',base=4);ax.axhline(0,color='black',lw=.6)
ax.set_xlabel('Assumed profiling throughput (candidate batches / cycle)');ax.set_ylabel('Mean reduction (%)');ax.legend()
save('分析成本敏感性.png')

diagnostics={'finite_break_even_scenarios':len(finite),'test_scenarios':len(breaks),
             'finite_break_even_median':float(np.median(finite)) if finite else None,
             'cost_sensitivity':sensitivity,
             'matrix_means_8_epochs':{n:dict(zip(methods,matrix[i].tolist())) for i,n in enumerate(names)},
             'family_means_8_epochs':{family:{m:float(np.mean([r['reduction'] for r in test if r['family']==family and r['epochs']==8 and r['method']==m])) for m in methods} for family in sorted({r['family'] for r in test})}}
(OUT/'diagnostics.json').write_text(json.dumps(diagnostics,indent=2,sort_keys=True)+'\n')
print(json.dumps({k:v for k,v in diagnostics.items() if k not in ('matrix_means_8_epochs','cost_sensitivity')},indent=2))
