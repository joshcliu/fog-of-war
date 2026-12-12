"""Independent Mac full-length screen; never pooled with Linux evidence."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):return json.loads(Path(path).read_text())


def wire(plan,spec,out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    manifest=read(ROOT/plan['manifest'])
    paths=[out/'candidate.jsonl',out/'parent.jsonl'];commands=[]
    for i,(arm,path) in enumerate(zip(('native','parent'),paths)):
        commands.append([manifest['pythonPath'],str(ROOT/'benchmarks/misty_native_exchange/local_wire.py'),
            '--arm',arm,*(['--exchange-library',str(ROOT/plan['library'])] if i==0 else []),'--bounded','--king-guard','--deadline-contract',
            '--seed',str(spec['seed']+1000000*i),'--stockfish',manifest['stockfish'],'--metrics',str(path)])
    ordered=commands if spec['color']=='white' else commands[::-1]
    names=['Native exchange (Mac screen)','Frozen Idle Budget (Mac screen)']
    names=names if spec['color']=='white' else names[::-1]
    save(out/'commands.json',ordered);start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
        white_name=names[0],black_name=names[1])
    save(out/'replay.json',replay)
    rows=[[json.loads(s) for s in p.read_text().splitlines()] if p.exists() else [] for p in paths]
    sides=[spec['color'],'black' if spec['color']=='white' else 'white']
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(seed=spec['seed'],color=spec['color'],stage=spec['stage'],result=result,score=score,
        reason=replay['reason'],failure=replay.get('failedSide'),plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
    save(out/'summary.json',summary)
    checked=dict(passed=False,errors=[],summary=summary)
    try:
        startup=audit(replay,dict(zip(sides,rows)),dict.fromkeys(sides,8192),spec)
        for i,group in enumerate(rows):
            assert group
            for row in group:
                assert 'timingProfile' not in row and row['virtualBytes']==0
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                assert 'materialShortcircuit' not in row and 'catastropheShortcircuit' not in row
                if i==0:
                    native=row['nativeExchange']
                    assert native['enabled'] is True and native['errors']==0
                    assert native['librarySha256']==plan['librarySha256']
                    assert 0<=native['timeouts']<=native['calls']
                else:assert 'nativeExchange' not in row
                assert len(row['roots'])<=32
        checked.update(passed=True,startup=startup,decisions=[len(g) for g in rows],
            emergencies=[sum(r['source']=='emergency' for r in g) for g in rows],
            incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in rows],
            maxCurrentWorlds=[max(r['currentWorlds'] for r in g) for g in rows],
            maxKingSampleWorlds=[max((r.get('kingGuard') or {}).get('worlds',0) for r in g) for g in rows],
            materialCompleted=[sum(k['name']=='_commit_material_check' and k['completed'] for r in g for k in r['guards']) for g in rows],
            materialSeconds=[sum(k['seconds'] for r in g for k in r['guards'] if k['name']=='_commit_material_check') for g in rows],
            nativeCalls=sum(r['nativeExchange']['calls'] for r in rows[0]),
            nativeTimeouts=sum(r['nativeExchange']['timeouts'] for r in rows[0]),
            catastropheCompleted=[sum(k['name']=='_catastrophe_prune' and k['completed'] for r in g for k in r['guards']) for g in rows],
            catastropheSeconds=[sum(k['seconds'] for r in g for k in r['guards'] if k['name']=='_catastrophe_prune') for g in rows],
            ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
    except (AssertionError,KeyError,ValueError,TypeError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json',checked)
    if not checked['passed']:raise AssertionError('Wire failure preserved: '+repr(checked['errors']))
    return checked


def schedule(plan):
    assert plan['status']=='registered' and plan['host']=='macOS'
    assert plan['games']==24 and plan['seedStart']>0
    assert plan['clock']==dict(base=180,increment=2,maxPlies=1000,wallSeconds=3000)
    assert plan['minimumPoints']==15 and plan['linuxValidated'] is False
    assert plan['confirmation'] is False and plan['promotion'] is False
    return [dict(stage='screen',seed=plan['seedStart']+pair,color=color,**plan['clock'])
        for pair in range(12) for color in (('white','black') if pair%2==0 else ('black','white'))]


def summarize(out, specs, attempts):
    rows=[]
    for spec in specs:
        folder=out/f"screen-{spec['seed']}-{spec['color']}"
        if (folder/'summary.json').exists():
            summary=read(folder/'summary.json')
            assert (summary['seed'],summary['color'])==(spec['seed'],spec['color'])
            assert summary['score'] in (None,0.,.5,1.)
            result=summary['result']
            expected=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
            assert result in ('*','1/2-1/2','1-0','0-1') and summary['score']==expected
            rows.append(dict(summary=summary,audit=read(folder/'audit.json') if (folder/'audit.json').exists() else None))
    clean=all(a['status']=='completed' and a.get('returncode')==0 and a.get('error') is None for a in attempts)
    clean=clean and all(r['audit'] and r['audit']['passed'] and not r['summary']['failure']
        and r['summary']['score'] is not None for r in rows)
    complete=len(rows)==len(specs)==len(attempts)==24 and clean
    points=sum(r['summary']['score'] or 0. for r in rows)
    return dict(completedGames=len(rows),expectedGames=len(specs),attemptsStarted=len(attempts),
        points=points,wins=sum(r['summary']['score']==1 for r in rows),
        draws=sum(r['summary']['score']==.5 for r in rows),losses=sum(r['summary']['score']==0 for r in rows),
        technicalFailures=sum(a['status']=='failed' for a in attempts),
        forfeits=sum(bool(r['summary']['failure']) for r in rows),cleanAudits=clean,partial=not complete,
        passed=complete and points>=15,goalComplete=False,linuxValidated=False,
        promotion=False,confirmation=False,strengthEvidence=True,evidenceHost='macOS',games=rows)


def contracts(plan,out):
    from copy import deepcopy
    specs=schedule(plan)
    assert len({(s['seed'],s['color']) for s in specs})==24
    assert all(sum(s['seed']==seed and s['color']==color for s in specs)==1
        for seed in range(plan['seedStart'],plan['seedStart']+12) for color in ('white','black'))
    rejected=0
    for field,value in [('games',20),('host','linux'),('minimumPoints',14.5),('promotion',True),('confirmation',True)]:
        broken=deepcopy(plan);broken[field]=value
        try:schedule(broken)
        except AssertionError:rejected+=1
        else:raise AssertionError('Invalid protocol accepted')
    def synthetic(label,points):
        folder=out/label;folder.mkdir();attempts=[]
        for i,spec in enumerate(specs):
            score=1. if i<int(points) else .5 if i==int(points) and points%1 else 0.
            game=folder/f"screen-{spec['seed']}-{spec['color']}";game.mkdir()
            result='1/2-1/2' if score==.5 else ('1-0' if (score==1)==(spec['color']=='white') else '0-1')
            save(game/'summary.json',dict(seed=spec['seed'],color=spec['color'],score=score,result=result,failure=None))
            save(game/'audit.json',dict(passed=True))
            attempts.append(dict(status='completed',returncode=0,error=None))
        return folder,attempts
    for points in (14.5,15.,18.):
        folder,attempts=synthetic('points-'+str(points),points);result=summarize(folder,specs,attempts)
        assert result['passed']==(points>=15) and not result['goalComplete'] and not result['linuxValidated']
    for damage in ('partial','failed-attempt','forfeit','failed-audit','unknown-outcome'):
        folder,attempts=synthetic(damage,18.)
        last=folder/f"screen-{specs[-1]['seed']}-{specs[-1]['color']}"
        if damage=='partial':attempts.pop();(last/'summary.json').unlink()
        elif damage=='failed-attempt':attempts[-1].update(status='failed',returncode=1)
        elif damage=='forfeit':
            row=read(last/'summary.json');row['failure']='white';save(last/'summary.json',row)
        elif damage=='failed-audit':save(last/'audit.json',dict(passed=False))
        else:
            row=read(last/'summary.json');row.update(score=None,result='*');save(last/'summary.json',row)
        assert not summarize(folder,specs,attempts)['passed'];rejected+=1
    folder,attempts=synthetic('corrupt-score',18.)
    last=folder/f"screen-{specs[-1]['seed']}-{specs[-1]['color']}"
    row=read(last/'summary.json');row['score']=1.;save(last/'summary.json',row)
    try:summarize(folder,specs,attempts)
    except AssertionError:rejected+=1
    else:raise AssertionError('Corrupted score accepted')
    return dict(passed=True,invalidContractsOrResultsRejected=rejected,syntheticOnly=True,newGames=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);p.add_argument('--contracts',action='store_true')
    a=p.parse_args();plan=read(a.plan);specs=schedule(plan)
    if a.contracts:
        save(a.output/'result.json',contracts(plan,a.output));return
    if a.index is not None:
        save(a.output/'result.json',wire(plan,specs[a.index],a.output));return
    assert sys.platform=='darwin'
    with locked_job(a.plan) as job:
        for prerequisite in plan['prerequisites']:assert read(ROOT/prerequisite)['passed']
        # Keep the exact safety-tested implementation and runtime. No new build.
        safety=read(ROOT/plan['safetyProtocol'])
        for path,digest in safety['hashes'].items():assert sha(ROOT/path)==digest,path
        save(job.out/'host.json',dict(platform=platform.platform(),cpuCount=os.cpu_count(),load=os.getloadavg()))
        save(job.out/'candidate-identity.json',dict(protocolSha256=sha(a.plan),
            nativeModuleHashes=job.runtime['nativeModuleHashes'],sourcePins=plan['hashes'],
            frozenSafetyProtocolSha256=sha(ROOT/plan['safetyProtocol']),
            librarySha256=sha(ROOT/plan['library']),
            defaultChanged=False,linuxValidated=False))
        folder=job.out/'contracts'
        job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
            '--contracts','--output',folder],60)
        assert read(folder/'result.json')['passed']
        for i,spec in enumerate(specs):
            label=f"screen-{spec['seed']}-{spec['color']}";folder=job.out/label
            job.record(activeGame=spec,hostLoadBeforeGame=os.getloadavg())
            try:
                job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                    '--index',i,'--output',folder],spec['wallSeconds'])
            finally:
                # Preserve failed/partial attempts and their available raw result.
                total=summarize(job.out,specs,job.state['attempts'][1:])
                save(job.out/'screen-summary.json',total)
                job.record(completedGames=total['completedGames'],points=total['points'],
                    technicalFailures=total['technicalFailures'],activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ['completedGames','points','wins','draws','losses','partial']}),flush=True)
        assert not total['partial']
        save(job.out/'gate.json',dict(passed=total['passed'],summary=total,protocolSha256=sha(a.plan),
            completedAt=datetime.now(timezone.utc).isoformat(),sourcePins=len(plan['hashes']),
            strengthEvidence=True,evidenceHost='macOS',linuxValidated=False,goalComplete=False,
            next='Independent Linux preflight and fresh Linux screen if locally useful; no promotion or automatic confirmation.'))


if __name__=='__main__':main()

