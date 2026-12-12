"""Independently check closed launcher validation results before another cohort."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--status',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assert not a.output.exists()
    report=dict(passed=False,strengthEvidence=False,inputHashes={})
    def read(path):
        data=path.read_bytes();report['inputHashes'][str(path)]=hashlib.sha256(data).hexdigest()
        return json.loads(data)
    try:
        plan=read(a.plan);status=read(a.status)
        job=next(j for j in status['jobs'] if j['id']==plan['id'])
        assert job['status']=='completed' and job['exitCode']==0 and job['processPresent'] is False
        out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
        assert read(out/'progress.json')['status']=='complete; independent review required'
        assert read(out/'gate.json')['actualMatchLaunches']==4
        m=read(ROOT/plan['baselineManifest']);remote=Path(m['source'].split('/.build/')[0])
        for path,expected in plan['expectedFilesSha256'].items():
            f=ROOT/path
            if f.exists():assert hashlib.sha256(f.read_bytes()).hexdigest()==expected,path
            else:assert path.startswith(('.build/','results/sketch5-2026-10-25/incumbent/reference/assets/')),path
        reports=[]
        for i,c in enumerate(plan['cases']):
            folder=out/f'case-{i}';gdir=folder/'game';stem=f"{c['seed']}-{c['color']}"
            execution=read(folder/'execution.json');assert execution['returncode']==0 and not execution.get('error')
            launch=read(folder/'command.json');assert launch['cpuLane']==plan['resources']['cpuAffinity']
            assert launch['command'][1]==str(remote/'benchmarks/misty_soft_selection/match_v2.py')
            commands=read(gdir/'commands.json')
            rg=remote/plan['output']/f'case-{i}/game'
            candidate=[m['python'],str(remote/'benchmarks/misty_soft_selection/adapter.py'),
                '--bounded','--king-guard','--deadline-contract','--coalesced-kluss','--resolve-throughout',
                '--tree-refinement','--soft-neighborhood','--source',m['source'],'--seed',str(c['seed']),'--stockfish',m['stockfish'],
                '--metrics',str(rg/(stem+'-metrics.jsonl'))]
            opponent=[str(remote/'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                '--mode','research','--seconds','1','--worlds','256','--capacity','1000000',
                '--retained-worlds','4096','--recovery-checkpoints','0','--seed',str(c['seed']+1000000),
                '--metrics',str(rg/(stem+'-opponent-metrics.jsonl'))]
            assert commands==([candidate,opponent] if c['color']=='white' else [opponent,candidate])
            replay=read(gdir/(stem+'.json'));frames=replay['frames']
            assert len(frames)==5 and not replay.get('failedSide') and not replay.get('warnings')
            assert not replay['protocol']['truncated']
            assert replay['timeControl']==dict(baseSeconds=c['base'],incrementSeconds=c['increment'])
            game=read(gdir/'summary.json')['games'][0];assert not game['failure'] and len(game['metrics'])==2
            for row in game['metrics']:
                audit_row(row);assert row['softNeighborhood'] and row['source']!='emergency'
                before,after=frames[row['ply']],frames[row['ply']+1];actor=row['ply']%2
                charged=before['clocks'][actor]+c['increment']-after['clocks'][actor]
                assert row['move']==after['move'] and row['decisionSeconds']<=charged+.002
                assert abs(row['inputClockSeconds']-before['clocks'][actor])<2e-6
                assert row['decisionSeconds']<=row['budgetSeconds']+.1
            for event in replay['protocol']['events']:
                t=event['text']
                if event['direction']=='input' and len(t)==64 and set(t)<=set('?-PNBRQKpnbrqk'):
                    assert t==frames[event['ply']][event['side']]
            audit=read(gdir/'audit.json')
            for key in ('candidateForfeits','opponentForfeits','clockAnomalies','overshoots',
                        'memoryViolations','missingMetrics','guardContractFailures'):assert not audit[key]
            reports.append(dict(**c,plies=4,candidateDecisions=2,passed=True))
        report.update(passed=True,remoteTerminalVerified=True,actualMatchLaunches=4,
            candidateDecisions=8,cases=reports,completedAt=job['completedAt'],
            limitation='Truncated launcher validation only. No strength score. Earlier stopped cohorts remain preserved.')
    except BaseException as error:
        report['error']=repr(error)
    report['createdAt']=datetime.now(timezone.utc).isoformat()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k!='inputHashes'},indent=2))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
