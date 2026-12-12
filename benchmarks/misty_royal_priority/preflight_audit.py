"""Read-only independent completion review; consumes no bot compute."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_royal_priority.audit import audit_decision
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--status',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    assert not a.output.exists()
    report=dict(passed=False,strengthEvidence=False,inputHashes={})
    def read(path):
        data=path.read_bytes();report['inputHashes'][str(path)]=hashlib.sha256(data).hexdigest();return json.loads(data)
    def lines(path):
        data=path.read_bytes();report['inputHashes'][str(path)]=hashlib.sha256(data).hexdigest();return list(map(json.loads,data.splitlines()))
    try:
        plan=read(a.plan);status=read(a.status);out=ROOT/plan['output']
        job=next(j for j in status['jobs'] if j['id']==plan['id'])
        assert job['status']=='completed' and job['exitCode']==0 and job['processPresent'] is False
        assert job['cpuAffinity']==plan['resources']['cpuAffinity'] and job['addressSpaceLimitGiB']==8
        assert read(out/'protocol.json')==plan
        state=read(out/'progress.json');gate=read(out/'gate.json')
        assert state['status']=='complete; separate game registration required' and gate['passed']
        assert gate['contractChecks']==12 and gate['parityPairs']==2 and gate['wireTurns']==8
        assert gate['startupTrials']==12 and gate['pairedPrivateDecisions']==48
        manifest=read(out/'manifest.json');assert manifest==read(ROOT/plan['baselineManifest'])
        remote_root=Path(manifest['source'].split('/.build/')[0])
        for path,expected in plan['expectedFilesSha256'].items():
            f=ROOT/path
            if f.exists():assert hashlib.sha256(f.read_bytes()).hexdigest()==expected,path
            else:assert path.startswith(('.build/','results/sketch5-2026-10-25/incumbent/reference/assets/')),path
        executions=[]
        for path in sorted(out.glob('*/execution.json')):
            execution=read(path);assert execution['returncode']==0 and not execution.get('error')
            command=read(path.parent/'command.json');assert command['cpuLane']==plan['resources']['cpuAffinity']
            assert command['command'][0]==manifest['python'];executions.append(path.parent.name)
        assert len(executions)==2+6+12+8+8 # contracts/saved + parity3arms + startup + wire + private
        for i in range(2):
            rows={mode:lines(out/f'fixed-{i}-{mode}/stdout.txt')[-1] for mode in ('parent','off','on')}
            assert rows['parent']['result']==rows['off']['result']
            for key in ('before','solution','roots','rng','counts','values','digest'):
                assert rows['on']['result'][key]==rows['off']['result'][key]
        starts=[read(out/f'startup-output-{i}/report.json') for i in range(12)]
        assert all(r['passed'] and 0<r['startupSeconds']<=2 for r in starts)
        wires=[read(out/f'wire-output-{i}/report.json') for i in range(8)]
        for i,(r,(mode,color)) in enumerate(zip(wires,plan['wireCases'])):
            assert r['passed'] and r['mode']==mode and r['color']==color and r['startupSeconds']<=2
            row=r['metrics'];assert row['decisionSeconds']<=5.1 and row['budgetSeconds']==5
            assert row['decisionSeconds']<=r['chargedSeconds']+.002
            assert row['inputClockSeconds']==180 and row['source']!='emergency' and row['move']==r['move']
            (audit_decision if mode=='on' else audit_row)(row)
        pairs=[]
        for i,case_path in enumerate(plan['privateCases']):
            case=read(ROOT/case_path);color=case['side'];idx=0 if color=='white' else 1
            stem=Path(case_path).stem
            replay_path=next(p for p in plan['privateSourceHashes'] if p.endswith('/'+stem+'.json'))
            replay=read(ROOT/replay_path);assert len(case['events'])<=len(replay['frames'])
            for e,f in zip(case['events'],replay['frames']):
                assert e['observation']==f[color]
                if e['kind']=='own':assert e['ownMove']==f['move']
                if 'clock' in e:assert e['clock']==f['clocks'][idx] and f['ply']%2==idx
            prompts=[(i,e) for i,e in enumerate(case['events']) if 'clock' in e];assert len(prompts)==12
            pair={}
            for arm in ('off','on'):
                rows=lines(out/f'private-output-{i}-{arm}/decisions.jsonl');assert len(rows)==12
                for row,(ply,e) in zip(rows,prompts):
                    assert row['ply']==ply and row['inputClockSeconds']==e['clock']
                    assert row['decisionSeconds']<=row['budgetSeconds']+.1
                    assert row['treeNodes']<=8192 and row['virtualBytes']<6*1024**3
                    (audit_decision if arm=='on' else audit_row)(row)
                pair[arm]=dict(decisions=12,emergencies=sum(r['source']=='emergency' for r in rows),
                    overrides=sum(bool((r.get('kingGuard') or {}).get('royalPriority',{}).get('changed')) for r in rows))
            assert pair['on']['emergencies']<=pair['off']['emergencies'];pairs.append(pair)
        saved=lines(out/'saved-tables/stdout.txt')[-1]
        assert saved['passed'] and saved['total']==845
        assert saved['development']['input']=='g1f2' and saved['development']['output']=='g1h2'
        report.update(passed=True,remoteTerminalVerified=True,completedAt=job['completedAt'],
            privatePairs=pairs,pairedDecisions=48,savedPolicyChanges=len(saved['changes']),
            startupMaxSeconds=max(r['startupSeconds'] for r in starts+wires),wireTurns=8,
            limitation='Diagnostics establish implementation/timing only; no game or host-admission guarantee.')
    except BaseException as error:
        report['error']=repr(error)
    report['createdAt']=datetime.now(timezone.utc).isoformat()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k!='inputHashes'},indent=2))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
