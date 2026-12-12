"""Fresh full-wire safety games, sequential and isolated from the Linux cohort."""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(path):return json.loads(Path(path).read_text())


def commands(plan,spec,out,plan_path):
    manifest=read(ROOT/plan['manifest']);result=[]
    for i,role in enumerate(('candidate','parent')):
        cmd=[manifest['pythonPath'],str(ROOT/'benchmarks/misty_threat_strata/wire.py'),
             '--study-plan',str(plan_path.resolve()),'--identity-output',str(out/(role+'-identity.json')),
             '--bounded','--king-guard','--deadline-contract','--seed',str(spec['seed']+i*1000000),
             '--stockfish',manifest['stockfish'],'--metrics',str(out/(role+'.jsonl'))]
        if i==0:cmd.append('--threat-strata')
        result.append(cmd)
    return result if spec['color']=='white' else result[::-1]


def match(plan,spec,out,plan_path):
    from referee import run_match
    from benchmarks.misty_threat_strata.game_audit import audit_game
    from benchmarks.misty_threat_strata.wire import FLAGS
    ordered=commands(plan,spec,out,plan_path);save(out/'commands.json',ordered)
    names=['Threat-stratified roots (Mac safety)','Frozen combined parent (Mac safety)']
    if spec['color']=='black':names.reverse()
    start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
                     white_name=names[0],black_name=names[1])
    save(out/'replay.json',replay)
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(spec,result=result,score=score,reason=replay['reason'],failure=replay.get('failedSide'),
                 plies=len(replay['frames'])-1,seconds=time.monotonic()-start,strengthEvidence=False,evidenceHost='macOS')
    save(out/'summary.json',summary)
    try:
        groups=[[json.loads(line) for line in (out/(role+'.jsonl')).read_text().splitlines()]
                if (out/(role+'.jsonl')).exists() else [] for role in ('candidate','parent')]
        audit=audit_game(plan,spec,replay,groups)
        for i,role in enumerate(('candidate','parent')):
            identity=read(out/(role+'-identity.json'))
            assert identity['threatStrata']==(i==0) and identity['runtimeFlags']==FLAGS
            for file,digest in identity['hashes'].items():assert plan['hashes'][file]==digest==sha(ROOT/file)
        audit.update(summary=summary,errors=[])
        save(out/'audit.json',audit);return audit
    except BaseException as exc:
        save(out/'audit.json',dict(passed=False,summary=summary,errors=[repr(exc)]));raise


def ledger(job):
    closed=[read(folder/'summary.json') for folder in job.out.iterdir()
            if folder.is_dir() and (folder/'summary.json').exists()]
    save(job.out/'closed-games.json',closed)
    safety=[g for g in closed if g['stage']=='safety']
    job.record(safetyGames=len(safety),diagnosticPoints=sum(g['score'] or 0. for g in safety),
               failures=sum(bool(g['failure']) for g in closed),
               failedAttempts=[a['id'] for a in job.state['attempts'] if a['status']=='failed'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        try:save(a.output/'result.json',match(plan,plan['games'][a.index],a.output,a.plan))
        except BaseException as exc:save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    assert read(ROOT/plan['controllerReview'])['passed'] and read(ROOT/plan['utilityReview'])['passed']
    assert len(plan['games'])==10 and len({(g['seed'],g['color']) for g in plan['games']})==10
    for base in (30,180):
        subset=[g for g in plan['games'] if g['stage']=='safety' and g['base']==base]
        assert len(subset)==4 and all({g['color'] for g in subset if g['seed']==s}=={'white','black'} for s in {g['seed'] for g in subset})
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
        save(job.out/'host.json',dict(platform=platform.platform(),cpuCount=os.cpu_count(),load=os.getloadavg()))
        reviews=[]
        for index,spec in enumerate(plan['games']):
            label=f"{spec['stage']}-{spec['seed']}-{spec['color']}";folder=job.out/label
            job.record(activeGame=spec)
            try:
                job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                    '--index',index,'--output',folder],spec['wallSeconds'])
            finally:ledger(job)
            audit=read(folder/'audit.json');assert audit['passed'];reviews.append(audit)
        safety=[r for r in reviews if r['summary']['stage']=='safety']
        checks=dict(eightGames=len(safety)==8,allClean=all(r['passed'] for r in safety),
                    activation=sum(r['applied'] for r in safety)>=8,
                    bothColors=all(sum(r['applied'] for r in safety if r['summary']['color']==c)>=1 for c in ('white','black')))
        save(job.out/'gate.json',dict(passed=all(checks.values()),checks=checks,results=reviews,
             protocolSha256=sha(a.plan),newSafetyGames=len(safety),defaultChanged=False,
             strengthEvidence=False,linuxValidated=False,goalAchieved=False,
             next='Independent terminal audit, then separate preregistered host-specific strength screen; no automatic games or promotion.'))
        job.record(activeGame=None,safetyGatePassed=all(checks.values()))


if __name__=='__main__':main()
