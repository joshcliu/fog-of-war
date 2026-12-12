"""Stop admissions at the Python 3.10 Misty infrastructure failure; allow live lanes to finish."""
import gzip
import json
import os
from pathlib import Path
import signal
import sys

root=Path(sys.argv[1]);job=sys.argv[2]
assert job=='sketch5-v7-overnight-field-2026-11-24-v2' and sys.argv[3]=='1'
folder=root/'results'/job
state=json.loads((root/'results/remote-jobs'/job/'state.json').read_bytes())
assert state['status']=='running' and state['id']==job
examples=[]
for replay in (folder/'replicate').glob('misty-*/replay.json.gz'):
    try:
        with gzip.open(replay,'rt') as f: game=json.load(f)
    except (OSError,EOFError,ValueError):continue
    if len(game['frames'])==1 and 'requires Linux CPython 3.14' in str(game.get('privateDiagnostics')):
        examples.append(game['id'])
    if len(examples)==2:break
assert len(examples)==2
parent=Path('/proc')/str(state['pid'])
assert parent.stat().st_uid==os.getuid()
children=(parent/'task'/str(state['pid'])/'children').read_text().split()
target=[]
for child in children:
    proc=Path('/proc')/child
    args=(proc/'cmdline').read_bytes().split(b'\0')
    if proc.stat().st_uid==os.getuid() and b'benchmarks/v7_overnight_field/linux_study.py' in args and ('benchmarks/plans/'+job+'.json').encode() in args:
        target.append(int(child))
assert len(target)==1
record=folder/'admission-drain.json'
with record.open('x') as f:
    json.dump(dict(reason='archived Misty CPython mismatch',evidence=examples,scheduler=target[0]),f)
os.kill(target[0],signal.SIGINT)
print('Admission drain requested for the verified study supervisor',target[0])
