"""Copy immutable trace receipts into the local evidence directory."""
import json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
study=json.loads((HERE/'plan.json').read_text())['id']
dest=HERE.parents[2]/'results/arena-route'/study
remote=json.loads((dest/'dispatch.json').read_text())['remote']
reader="""from pathlib import Path
import sys,json
p=Path(sys.argv[1]); names=['start.json','build.json','error.json','decision.json']
if (p/'decision.json').is_file():names+=['values.tsv','333-candidate/roots.tsv','333-candidate/decisions.json']
print(json.dumps({k:(p/k).read_text() for k in names if (p/k).is_file()}))"""
receipts=json.loads(subprocess.check_output(['python3',HERE.parent/'tools/remote.py','--stdin','python3 -B - '+remote],input=reader.encode()))
for name,data in receipts.items():
    path=dest/name
    if path.exists():
        if path.read_text()!=data:raise ValueError(f'Changed immutable receipt {name}')
        continue
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:f.write(data)
print(list(receipts))
if 'decision.json' in receipts:
    d=json.loads(receipts['decision.json']);print(d['chosen'],d['alternative'],d['actualSolverUtility'])
