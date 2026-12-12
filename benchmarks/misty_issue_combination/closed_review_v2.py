"""Engine-free independent inspection of a completed growth preflight."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=read(a.plan);out=ROOT/plan['output'];progress=read(out/'progress.json');gate=read(out/'gate.json')
    assert plan==read(out/'protocol.json')
    assert gate['passed'] and gate.get('mechanismGatePassed') and gate.get('controllerGatePassed')
    expected={'contracts','interrupt-0-on'}|{f'fixed-{i}-{arm}' for i in range(4) for arm in ('parent','off','on')}|{f'controller-{i}-{arm}' for i in range(4) for arm in ('parent','on')}
    attempts=progress['attempts'];assert len(attempts)==22 and {s['label'] for s in attempts}==expected
    assert all(s['status']=='completed' and s['returncode']==0 and s['peakProcessTreeRssBytes']<6*1024**3 for s in attempts)
    for name,digest in plan['hashes'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    manifest=read(out/'manifest.json');pins=manifest['hashes'];base=plan['build']
    changed=[]
    for name,digest in pins.items():
        prefix=base+'/candidate/'
        if name.startswith(prefix):
            counterpart=base+'/parent/'+name[len(prefix):]
            assert counterpart in pins
            if digest!=pins[counterpart]:changed.append(name[len(prefix):])
    assert sorted(changed)==['source/src/fow_bounded.py','source/src/fow_chess/cfr/gt_cfr.py']
    assert not manifest['nativeRebuilt'] and not manifest['defaultEnabled']
    results={name:read(out/name/'result.json') for name in expected}
    for name,r in results.items():
        assert r['passed']
        if name=='contracts':continue
        assert r['privateInputsOnly'] and not r['strengthEvidence']
        f=r['fingerprint'];q=f['policy']
        assert q and all(math.isfinite(v) and v>=0 for v in q.values()) and abs(sum(q.values())-1)<1e-6
        assert all(math.isfinite(v) for v in f['values'].values())
        assert f['treeNodes']<=8192 and len(f['roots'])<=32
        cps=r['trace']['checkpoints']
        assert cps and all(c['iterations']<d['iterations'] and c['nodes']<=d['nodes'] and c['expansions']<=d['expansions'] for c,d in zip(cps,cps[1:]))
        for c in cps:
            assert abs(sum(c['policy'].values())-1)<1e-6
            assert all(math.isfinite(v) and v>=0 for v in c['policy'].values())
        if name.endswith('-on'):
            assert r['trace']['operations']['expand_node']['calls']<=100
    fixed=[]
    for i in range(4):
        parent,off,on=(results[f'fixed-{i}-{arm}'] for arm in ('parent','off','on'))
        assert parent['before']==off['before']==on['before']
        assert parent['fingerprint']==off['fingerprint']
        assert parent['trace']['checkpoints']==off['trace']['checkpoints']
        assert on['fingerprint']['iterations']==512 and not on['interrupted']
        assert parent['interrupted']==off['interrupted'] and parent['trace']['stops']==off['trace']['stops']
        for r in (parent,off):
            if not r['interrupted']:assert r['fingerprint']['iterations']==512
            else:
                stops=r['trace']['stops'];assert stops and 0<r['fingerprint']['iterations']<512
                assert all(x['operation']=='expand_node' and x['reason']=='bounded tree capacity'
                    and x['nodes']<=8192 and x['nodes']+256>8192 for x in stops)
        b=parent['trace']['operations']['expand_node']['completed'];c=on['trace']['operations']['expand_node']['completed']
        reached=[x for x in on['trace']['checkpoints'] if x['expansions']==100]
        refine=reached[-1]['iterations']-reached[0]['iterations'] if reached else 0
        fixed.append(dict(index=i,parentExpansions=b,candidateExpansions=c,refinementIterations=refine,
            parentNodes=parent['fingerprint']['treeNodes'],candidateNodes=on['fingerprint']['treeNodes'],
            parentMove=parent['fingerprint']['move'],candidateMove=on['fingerprint']['move'],
            mechanism=c>=25 and c>b and refine>=32))
    assert sum(x['mechanism'] for x in fixed)>=2
    interrupted=results['interrupt-0-on'];trace=interrupted['trace']
    assert interrupted['interrupted'] and trace['forcedAt']==interrupted['fingerprint']['iterations']
    assert trace['checkpoints'][-1]['policy']==interrupted['fingerprint']['policy']
    controllers=[]
    for i in range(4):
        parent,on=(results[f'controller-{i}-{arm}'] for arm in ('parent','on'))
        assert parent['before']==on['before'] and parent['fingerprint']['roots']==on['fingerprint']['roots']
        assert parent['decision']['budgetSeconds']==on['decision']['budgetSeconds']
        for r in (parent,on):
            row=r['decision'];assert row['source'] in ('search','search_checkpoint')
            assert row['kingGuard']['completed'] and row['decisionSeconds']<=row['budgetSeconds']+.1
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
            assert row['snapshot']==r['before']['snapshot']
        controllers.append(dict(index=i,parentSeconds=parent['decision']['decisionSeconds'],
            candidateSeconds=on['decision']['decisionSeconds'],parentIterations=parent['fingerprint']['iterations'],
            candidateIterations=on['fingerprint']['iterations']))
    report=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
        sourcePinsVerified=len(plan['hashes']),completedProcesses=22,fixed=fixed,controllers=controllers,
        defaultOffParity=True,completedCheckpointRetained=True,mechanismGatePassed=True,controllerGatePassed=True,
        nativeChanged=False,newGames=0,strengthEvidence=False,defaultChanged=False,
        limitations=['Four fixed histories are correlated development cases from one game.',
                     'Whole-controller tests use historical private-root exports, not ordinary full games.',
                     'No efficacy or general-strength claim follows; current frozen parent itself may have defects.'])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('fixed','controllers','limitations')}))


if __name__=='__main__':main()
