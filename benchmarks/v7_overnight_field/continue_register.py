from pathlib import Path
import json
import gzip
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_overnight_field.build import HERE,ROOT,digest
from unittest.mock import patch

ID='sketch5-v7-overnight-field-2026-11-24-v3'

def register():
    previous=openings.PLANS/(ID[:-1]+'2.json')
    target=openings.PLANS/(ID+'.json')
    p=json.loads(previous.read_bytes())
    old=ROOT/p['output']
    job=ROOT/'results/remote-jobs'/p['id']/'state.json'
    assert json.loads(job.read_bytes())['status']=='failed' and (old/'admission-drain.json').exists()
    assert not (old/'screen').exists()
    s=p['studies']; parent=json.loads((old/'build.json').read_bytes())
    pins={}
    invalid=[]
    checks=[old/'admission-drain.json',old/'build.json',old/'brain',old/'night-contract',old/'reference-contract',old/'smoke-summary.json']
    for spec in sorted((old/'replicate').glob('*/spec.json')):
        folder=spec.parent; f=folder/'audited.json';r=json.loads(f.read_bytes())
        assert (folder/'receipt.json').exists() and r['id']==folder.name
        if r['opponent']=='misty':
            with gzip.open(folder/'replay.json.gz','rt') as fh:g=json.load(fh)
            assert r['plies']==0 and r['forfeit'] and 'requires Linux CPython 3.14' in str(g['privateDiagnostics'])
            invalid.append(r['id'])
        else:
            assert 'usage' in r
            pins[r['id']]=digest(f)
        checks.extend([spec,f])
    for f in checks:p['remoteHashes'][str(f.relative_to(ROOT))]=digest(f)
    for f in (previous,HERE/'continuation.py',HERE/'continue_register.py',ROOT/'scripts/remote_compute.py',ROOT/'scripts/drain_v7_overnight.py',ROOT/'benchmarks/misty_thp/launch.py'):
        p['hashes'][str(f.relative_to(ROOT))]=digest(f)
    p.update(id=ID,output='results/'+ID,previousField=str(old.relative_to(ROOT)),runner='benchmarks/v7_overnight_field/continuation.py',
             playingSha=parent['brain'],mistyPython='.build/misty-system-allocator-v1/venv/bin/python',inheritedRows=pins,
             archivedMistyInfrastructureFailures=invalid)
    lines=[]
    with patch.object(openings,'TARGET',target):
        for i in range(7):
            for line in openings.fresh_openings(4280012200+i):
                if line not in lines:lines.append(line)
    assert len(lines)>=62
    s['replicate']['opponents']=['v7','v6']
    p['studies']={'runtime':dict(firstSeed=4290100001,openings=lines[:2],modes=['v7'],opponents=['misty','greedy'],baseline='v7'),
                  'replicate':s['replicate'],
                  'misty-replication':dict(firstSeed=4290500001,openings=lines[2:62],modes=['v7','filter','score'],opponents=['misty'],baseline='v7'),
                  'screen':s['screen'],'confirm':s['confirm']}
    p['runtimeAmendment']='Retain all 24 completed playing checks. Keep all valid v7/v6 replication fixtures exactly once, with hashes linking inherited results, and finish only the unplayed ones. Preserve every zero-ply Misty setup failure separately; exclude those fixtures from inference. Retire the entire original Misty-only replication stratum, and preregister 60 new independent Misty openings in both colors with the same three focal bots. Invoke exactly the archived CPython 3.14 Misty runtime and process-only THP mode used in the prior successful field. First require eight real full games covering both colors against Misty and the greedy rules player, with zero forfeits. Refuse any later runtime/version error. The screen and fresh four-rival confirmation keep all original fixtures. All actor binaries and selection rules unchanged. No wall cutoff.'
    if target.exists():assert json.loads(target.read_bytes())==p
    else:
        with target.open('x') as f:json.dump(p,f,indent=2);f.write('\n')
    print('inherited',len(pins),'archived failures',len(invalid))

if __name__=='__main__':register()
