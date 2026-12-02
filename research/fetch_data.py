"""Fetch the fixed public benchmark list without editing the historical catalog."""
import concurrent.futures
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    protocol_bytes = (ROOT / 'protocol.json').read_bytes()
    protocol = json.loads(protocol_bytes)
    folder = ROOT / 'data'
    folder.mkdir(exist_ok=True)
    def fetch(item):
        split, family, name = item
        url = f'https://math.nist.gov/pub/MatrixMarket2/Harwell-Boeing/{family}/{name}.mtx.gz'
        target = folder / f'{name}.mtx.gz'
        if not target.exists():
            request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(request, timeout=45) as response:
                content = response.read()
            if content[:2] != b'\x1f\x8b':
                raise ValueError(f'Not a gzip matrix: {url}')
            target.write_bytes(content)
        return {'name': name, 'family': family, 'split': split, 'url': url,
                'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}
    items = [(split, family, name) for split in ('development', 'test')
             for family, names in protocol[split].items() for name in names]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        records = list(pool.map(fetch, items))
    value = {'protocol_sha256': hashlib.sha256(protocol_bytes).hexdigest(), 'datasets': records}
    target = ROOT / 'catalog.json'
    if target.exists() and json.loads(target.read_text()) != value:
        raise ValueError('Catalog changed; inspect input hashes before replacing it')
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    print(f'Verified {len(records)} public matrices')


if __name__ == '__main__':
    main()
