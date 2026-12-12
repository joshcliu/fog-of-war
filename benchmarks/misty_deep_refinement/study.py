"""Preregistered search composition: factorial mechanics, then gated wire safety."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def wire(plan,spec,source,stockfish,out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    color=spec['color'];paths=[out/'candidate.jsonl',out/'parent.jsonl'];commands=[]
    for index in range(2):
        commands.append([sys.executable,str(ROOT/'benchmarks/misty_deep_refinement/adapter.py'),
            '--local-portable',*REQUIRED,*(['--deep-refinement','--source',source] if index==0 else []),
            '--seed',str(spec['seed']+index*1000000),'--stockfish',stockfish,'--metrics',str(paths[index])])
    ordered=commands if color=='white' else commands[::-1];save(out/'commands.json',ordered)
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'])
    save(out/'replay.json',replay)
    assert not replay.get('failedSide') and replay['result']!='*',replay['reason']
    rows=[[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
    sides=[color,'black' if color=='white' else 'white']
    startup=audit_protocol(replay,dict(zip(sides,rows)),{s:'bounded-misty' for s in sides},spec)
    for group in rows:
        for row in group:audit_idle(row)
    return dict(passed=True,result=replay['result'],reason=replay['reason'],plies=len(replay['frames'])-1,
        emergencies=[sum(r['source']=='emergency' for r in group) for group in rows],
        interruptions=[sum(r['searchInterrupted'] for r in group) for group in rows],
        startup=startup,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path)
    p.add_argument('--wire-index',type=int);p.add_argument('--source');p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.wire_index is not None:
        runtime=json.loads((ROOT/plan['manifest']).read_text())
        result=wire(plan,plan['safety'][a.wire_index],a.source,runtime['stockfish'],a.output)
        save(a.output/'result.json',result);return
    with locked_job(a.plan) as job:
        probe=[job.runtime['pythonPath'],str(ROOT/'benchmarks/misty_deep_refinement/probe.py'),'--plan',a.plan.resolve()]
        build=job.run('build',[*probe,'--mode','build','--output',job.out/'build'],90)
        overlay=json.loads((build/'result.json').read_text());source=overlay['source']
        def verify():
            for name,h in overlay['hashes'].items():assert sha(name)==h,name
        def run(label,mode,arm=None,seed=None):
            verify();folder=job.run(label,[*probe,'--mode',mode,*(['--arm',arm,'--seed',seed] if arm else []),
                '--source',source,'--stockfish',job.runtime['stockfish'],'--output',job.out/label],90)
            verify();v=json.loads((folder/'result.json').read_text());assert v['passed'];return v
        run('structural','structural')
        for seed in plan['paritySeeds']:
            parent=run(f'parity-{seed}-parent','parity','parent',seed)
            off=run(f'parity-{seed}-off','parity','off',seed)
            assert parent['fingerprint']==off['fingerprint'] and parent['before']==off['before']
        groups=[]
        for seed in plan['capacitySeeds']:
            outputs={arm:run(f'capacity-{seed}-{arm}','capacity',arm,seed)
                for arm in ['parent','off','descendant','refinement','both']}
            for row in outputs.values():
                assert row['before']==outputs['parent']['before']
                assert row['fingerprint']['roots']==outputs['parent']['fingerprint']['roots']
            assert outputs['parent']['fingerprint']==outputs['off']['fingerprint']
            group=dict(seed=seed,arms={k:dict(iterations=v['fingerprint']['iterations'],
                nodes=v['fingerprint']['treeNodes'],move=v['fingerprint']['move'],seconds=v['seconds'],
                maxExpandedDepth=v['observed']['maxExpandedDepth'],maskCalls=v['observed']['maskCalls'],
                frozenCheckpoints=sum(c['frozen'] for c in v['checkpoints']),error=v['error']) for k,v in outputs.items()})
            groups.append(group)
        checks=dict(
            deeper=all(g['arms']['both']['maxExpandedDepth']>=4 and g['arms']['parent']['maxExpandedDepth']<=3 for g in groups),
            refinements=all(g['arms']['both']['frozenCheckpoints']>=1 and g['arms']['both']['iterations']>g['arms']['descendant']['iterations'] for g in groups),
            individualRefinement=all(g['arms']['refinement']['frozenCheckpoints']>=1 and g['arms']['refinement']['iterations']>g['arms']['parent']['iterations'] for g in groups))
        save(job.out/'factorial.json',dict(checks=checks,groups=groups,passed=all(checks.values()),strengthEvidence=False))
        if not all(checks.values()):
            save(job.out/'gate.json',dict(passed=False,reason='factorial mechanism gate',checks=checks,strengthEvidence=False));return
        for seed in plan['deadlineSeeds']:
            for arm in ['parent','both']:run(f'deadline-{seed}-{arm}','deadline',arm,seed)
        save(job.out/'mechanism-gate.json',dict(passed=True,groups=groups,source=source,sourceHashes=overlay['hashes'],strengthEvidence=False))
        safety=[]
        for index,spec in enumerate(plan['safety']):
            verify();label=f"safety-{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder=job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--wire-index',index,'--source',source,'--output',job.out/label],spec['wallSeconds'])
            verify();result=json.loads((folder/'result.json').read_text());assert result['passed'];safety.append(result)
        save(job.out/'gate.json',dict(passed=True,mechanismPassed=True,safetyGames=len(safety),safety=safety,
            groups=groups,protocolSha256=sha(a.plan),strengthEvidence=False,linuxValidated=False,
            next='Separate Linux preflight and strength protocol after the existing cohort releases ownership.'))
        save(job.out/'completion-audit.json',dict(passed=True,sourcePins=len(plan['hashes']),overlayFiles=len(overlay['hashes']),
            processes=len(job.state['attempts']),failures=0,completedAt=datetime.now(timezone.utc).isoformat(),strengthEvidence=False))


if __name__=='__main__':main()
