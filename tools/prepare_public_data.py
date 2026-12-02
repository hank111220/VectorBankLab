"""Retrieve pinned public inputs and verify every archive before local use."""
from pathlib import Path
import hashlib,json,urllib.request
ROOT=Path(__file__).resolve().parents[1]
def main():
    for catalog,folder in [('research/catalog.json','research/data'),('data/catalog.json','data/source')]:
        value=json.loads((ROOT/catalog).read_text(encoding='utf-8'))
        records=value.get('datasets',value.get('items',[]))
        if isinstance(records,dict):records=[dict(v,name=k) for k,v in records.items()]
        if not records:raise ValueError('No dataset records in '+catalog)
        for item in records:
            target=ROOT/folder/(item['name']+'.mtx.gz')
            if not target.exists():
                req=urllib.request.Request(item['url'],headers={'User-Agent':'VectorBankLab/0.4.0'})
                with urllib.request.urlopen(req,timeout=60) as r:content=r.read()
                if hashlib.sha256(content).hexdigest()!=item['sha256']:raise ValueError('Input hash mismatch: '+item['name'])
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(content)
            if hashlib.sha256(target.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Input hash mismatch: '+item['name'])
        print('PASS pinned inputs: '+catalog+' ('+str(len(records))+')')
if __name__=='__main__':main()
