"""Fetch append-only receipts and save the latest progress separately."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    study = json.loads((HERE / 'plan.json').read_text())['id']
    dest = HERE.parents[3] / 'results/arena-route' / study
    remote = json.loads((dest / 'dispatch.json').read_text())['remote']
    known = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.glob('*.json')}
    code = 'known = ' + repr(known) + '\n' + """from pathlib import Path
import hashlib,json,sys
p=Path(sys.argv[1])
files=[q for q in p.glob('*.json') if q.name not in ('plan.json','inputs.json','prior-decision.json')]
output={}
for q in files:
    b=q.read_bytes()
    if hashlib.sha256(b).hexdigest()==known.get(q.name) and q.name not in ('progress.json','error.json','decision.json','semantic.json','qualification.json'):
        continue
    try: json.loads(b)
    except json.JSONDecodeError: continue
    output[q.name]=b.decode()
print(json.dumps(output))"""
    encoded = subprocess.check_output(['python3', HERE.parents[1] / 'tools/remote.py', '--stdin',
                                       'python3 -B - ' + remote], input=code.encode())
    receipts = json.loads(encoded)
    for name, data in receipts.items():
        target = dest / name
        if target.exists() and target.read_text() == data:
            continue
        if name == 'progress.json':
            tmp = target.with_suffix('.partial')
            tmp.write_text(data)
            tmp.replace(target)
        else:
            with target.open('x') as out:
                out.write(data)
    for name in ['progress.json', 'semantic.json', 'error.json', 'decision.json']:
        if name in receipts:
            d = json.loads(receipts[name])
            print(name, {k:v for k,v in d.items() if k != 'panel'})
    if 'qualification.json' in receipts:
        d = json.loads(receipts['qualification.json'])
        print('qualification', d['fixture'], sum(map(len,d['parity'].values())))
