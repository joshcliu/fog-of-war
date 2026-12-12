"""Locked, non-playing validation of frozen commands, scores and saved replays."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def rejected(fn):
    try:
        fn()
    except (AssertionError, ValueError, KeyError):
        return
    raise AssertionError('Invalid input was accepted')


def contracts(plan):
    from benchmarks.misty_validation.contracts import command_for, schedule, summarize, all_opponents_pass, OPPONENTS, FAILURES
    roster = json.loads((ROOT/plan['roster']).read_text())
    manifest = json.loads((ROOT/roster['opponents'][2]['runtimeManifest']).read_text())
    for spec in roster['opponents']:
        cmd = command_for(ROOT, spec, manifest, 7, Path('/tmp/validation-metrics'))
        offset = 2 if spec['kind'] == 'bounded-misty' else 1
        assert cmd[offset:offset+len(spec['flags'])] == spec['flags']
        assert cmd.count('--seed') == cmd.count('--metrics') == 1
        assert ('--stockfish' in cmd) == (spec['kind'] == 'bounded-misty')
        if spec['id'] == 'adaptive':
            assert '--aux-recovery' not in cmd and cmd[cmd.index('--worlds')+1] == '256'
        if spec['id'] == 'auxiliary':
            assert '--aux-recovery' in cmd and cmd[cmd.index('--worlds')+1] == '4096'
    rejected(lambda: command_for(ROOT, {'kind': 'unknown'}, manifest, 1, Path('/tmp/x')))
    # Synthetic schedule only: these are not allocated game seeds.
    design = {'opponents': {n: {s+'SeedStart': 10000*j+1000*i for i,s in enumerate(('safety-short','safety-normal','screen'),1)}
                           for j,n in enumerate(OPPONENTS,1)},
              'safety-short': {'gamesPerOpponent': 2},
              'safety-normal': {'gamesPerOpponent': 2}, 'screen': {'gamesPerOpponent': 24}}
    schedules = [schedule(design, s) for s in ('safety-short','safety-normal','screen')]
    assert list(map(len, schedules)) == [10,10,120]
    assert len({g for stage in schedules for g in stage}) == 140
    assert len({g[1] for stage in schedules for g in stage}) == 70
    for n in OPPONENTS:
        subset = [g for g in schedules[2] if g[0] == n]
        assert len(subset) == 24 and [g[2] for g in subset] == ['black','white']*12
    keys = [g for g in schedules[2] if g[0] == 'adaptive']
    audits = [dict(passed=True) for _ in keys]
    attempts = [dict(returncode=0) for _ in keys]
    for points in (15.,17.5,18.,24.):
        scores = [1.]*int(points)+([.5] if points%1 else [])
        scores += [0.]*(24-len(scores))
        games = [dict(opponent=n,seed=s,color=c,score=v,failure=None,
                      result='1/2-1/2' if v==.5 else ('1-0' if (v==1)==(c=='white') else '0-1'))
                 for (n,s,c),v in zip(keys,scores)]
        total = summarize(games,audits,attempts,keys)
        assert total['goalScoreReached'] == (points >= 18)
        assert not total['confirmationPassed'] and not total['promotion']
    for side in ('black','white'):
        bad=deepcopy(games);bad[0]['failure']=side
        assert not summarize(bad,audits,attempts,keys)['goalScoreReached']
    for field in FAILURES:
        bad=deepcopy(audits);bad[0][field]=1
        assert not summarize(games,bad,attempts,keys)['goalScoreReached']
    assert not summarize(games[:-1],audits[:-1],attempts[:-1],keys)['goalScoreReached']
    assert not summarize(games,audits,attempts+[dict(returncode=1)],keys)['goalScoreReached']
    rejected(lambda: summarize(games+[games[0]],audits,attempts,keys))
    for key,value in [('seed',-1),('opponent','auxiliary'),('score',.75),('result','*')]:
        bad=deepcopy(games);bad[0][key]=value
        rejected(lambda: summarize(bad,audits,attempts,keys))
    totals={n:deepcopy(total) for n in OPPONENTS}
    assert all_opponents_pass(totals)
    totals['auxiliary']['points']=17.5;assert not all_opponents_pass(totals)
    totals.pop('auxiliary');assert not all_opponents_pass(totals)
    return dict(passed=True,opponents=5,scheduledSafetyGames=20,scheduledStrengthGames=120,
                frozenCommands=True,fullCohortAndFailureChecks=True,strengthEvidence=False)


def fixture(plan, item):
    from benchmarks.misty_validation.audit import audit_game
    folder=ROOT/item['folder'];game=json.loads((folder/'summary.json').read_text())['games'][0]
    replay=json.loads((folder/game['replay']).read_text())
    assert not game['failure'] and json.loads((folder/'audit.json').read_text())['passed']
    source=json.loads((ROOT/item['sourceProtocol']).read_text())
    sides=[game['color'],'white' if game['color']=='black' else 'black']
    specs=dict(zip(sides,[source['bots'][n] for n in item['botNames']]))
    paths=[folder/f"{game['seed']}-{game['color']}{suffix}" for suffix in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    rows={s:[json.loads(line) for line in p.read_text().splitlines()] for s,p in zip(sides,paths)}
    clock=source[item['stage']]
    report=audit_game(replay,rows,specs,clock)
    # Every interface must reject corrupted observations, accounting and telemetry.
    for mutation in ('private-observation','other-clock','missing-metric','elapsed'):
        bad_replay,bad_rows=deepcopy(replay),deepcopy(rows)
        if mutation=='private-observation':
            e=next(e for e in bad_replay['protocol']['events'] if e['direction']=='input' and len(e['text'])==64)
            e['text']=('?' if e['text'][0]!='?' else '-')+e['text'][1:]
        elif mutation=='other-clock':bad_replay['frames'][1]['clocks'][1]+=1
        elif mutation=='missing-metric':bad_rows[sides[1]].pop()
        else:bad_rows[sides[1]][0]['decisionSeconds']+=1000
        rejected(lambda:audit_game(bad_replay,bad_rows,specs,clock))
    if '--early-king-guard' in specs[sides[0]]['flags']:
        for mutation in ('computedBeforeSearch','endpoint','digest'):
            bad=deepcopy(rows);r=next(r for r in bad[sides[0]] if r['source'].startswith('search'))
            r['kingGuard'][mutation]={'computedBeforeSearch':False,'endpoint':-1,'digest':'stale'}[mutation]
            rejected(lambda:audit_game(replay,bad,specs,clock))
    return dict(passed=True,id=item['id'],decisions=sum(len(x) for x in rows.values()),
                audit=report,corruptionsRejected=True,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--case');a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.case:
        result=contracts(plan) if a.case=='contracts' else fixture(plan,next(x for x in plan['fixtures'] if x['id']==a.case))
        print(json.dumps(result),flush=True);return
    with locked_job(a.plan) as job:
        results=[]
        for name in ['contracts',*[x['id'] for x in plan['fixtures']]]:
            folder=job.run(name,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--case',name],120)
            result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed'];results.append(result)
        save(job.out/'gate.json',dict(passed=True,processes=len(results),results=results,
            rosterSha256=sha(ROOT/plan['roster']),strengthEvidence=False,dispatchAllowed=False))


if __name__=='__main__':main()
