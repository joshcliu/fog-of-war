"""Validate score/failure accounting and real replay cap/clock guard checks."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_capacity_early.strength import summarize
from benchmarks.misty_tree_capacity.safety import audit


def checks(plan, replay_folder):
    specs = plan['games']
    assert len(specs) == 24 and len({(g['seed'],g['color']) for g in specs}) == 24
    assert len({g['seed'] for g in specs}) == 12
    assert all({g['color'] for g in specs if g['seed']==s}=={'white','black'} for s in {g['seed'] for g in specs})
    assert all((g['stage'],g['base'],g['increment'],g['maxPlies'])==('screen',180,2,1000) for g in specs)
    audited = [dict(passed=True) for _ in specs]
    attempts = [dict(returncode=0) for _ in specs]
    def games_for(points):
        scores = [1.]*int(points) + ([.5] if points%1 else [])
        scores += [0.]*(24-len(scores))
        games = []
        for spec, score in zip(specs,scores):
            winning = '1-0' if spec['color']=='white' else '0-1'
            result = '1/2-1/2' if score==.5 else winning if score==1 else ('0-1' if winning=='1-0' else '1-0')
            games.append(dict(opponent='parent',seed=spec['seed'],color=spec['color'],score=score,result=result,failure=None))
        return games
    for points in (14.5,15,17.5,18,24):
        total = summarize(plan,games_for(points),audited,attempts)
        assert total['screenPassed']==(points>=15) and total['goalScoreReached']==(points>=18)
        assert not total['goalComplete'] and not total['confirmationPassed'] and not total['promotion']
    games = games_for(18)
    assert not summarize(plan,games[:-1],audited[:-1],attempts[:-1])['screenPassed']
    assert not summarize(plan,games,audited,attempts+[dict(returncode=1)])['screenPassed']
    rejected = []
    for key in ('candidateForfeits','opponentForfeits','clockAnomalies','protocolErrors','memoryViolations','missingMetrics'):
        bad = deepcopy(audited); bad[0][key]=1
        assert not summarize(plan,games,bad,attempts)['screenPassed']; rejected.append(key)
    for change in ('duplicate','unregistered','wrong-score'):
        bad = deepcopy(games)
        if change=='duplicate':bad[-1]=deepcopy(bad[0])
        elif change=='unregistered':bad[-1]['seed']+=10000000
        else:bad[0]['score']=.5
        try:summarize(plan,bad,audited,attempts)
        except ValueError:rejected.append(change)
        else:raise AssertionError('Bad score/schedule accepted: '+change)
    replay = json.loads((replay_folder/'replay.json').read_text())
    rows = {s:[json.loads(v) for v in (replay_folder/name).read_text().splitlines()]
            for s,name in [('white','candidate.jsonl'),('black','parent.jsonl')]}
    caps = dict(white=32768,black=8192)
    clock = dict(base=180,increment=2)
    assert any(r['treeNodes']>8192 for r in rows['white'])
    audit(replay,rows,caps,clock)
    for label in ('candidate-cap','parent-cap','wrong-clock','missing-king-table','stale-table'):
        bad = deepcopy(rows)
        if label=='candidate-cap':bad['white'][0]['treeNodes']=32769
        elif label=='parent-cap':bad['black'][0]['treeNodes']=8193
        elif label=='wrong-clock':bad['white'][0]['inputClockSeconds']+=1
        elif label=='missing-king-table':bad['white'][0]['kingGuard']['completed']=False
        else:bad['white'][0]['kingGuard']['digest']='wrong'
        try:audit(replay,bad,caps,clock)
        except AssertionError:rejected.append(label)
        else:raise AssertionError('Invalid wire evidence accepted: '+label)
    return dict(passed=True,scheduledGames=24,balanced=True,rejectedCorruptions=rejected,
                checkedRealDecisions=sum(map(len,rows.values())),strengthEvidence=False)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args(); spec=json.loads(args.plan.read_text())
    plan=json.loads((ROOT/spec['cohortProtocol']).read_text())
    if args.check:
        print(json.dumps(checks(plan,ROOT/spec['replayFolder'])));return
    with locked_job(args.plan) as job:
        folder=job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--check'],60)
        result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1])
        assert result['passed']
        save(job.out/'gate.json',dict(passed=True,cohortSha256=sha(ROOT/spec['cohortProtocol']),
            checks=result,strengthEvidence=False))


if __name__=='__main__':
    main()
