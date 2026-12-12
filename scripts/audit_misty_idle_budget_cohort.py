"""Terminal all-attempt audit, after the closed-replay auditor has covered all games.

Read-only result analysis. This cannot launch, resume, tune or promote a bot.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(games):
    pairs = {}
    for game in games:
        pair = pairs.setdefault(game['seed'], {})
        assert game['color'] not in pair
        pair[game['color']] = game['score']
    assert all(set(p) == {'black','white'} for p in pairs.values())
    means = [(p['black']+p['white'])/2 for p in pairs.values()]
    if len(means) < 2 or len(set(means)) == 1:
        return None
    rng = random.Random(7980)
    draws = sorted(sum(rng.choice(means) for _ in means)/len(means) for _ in range(10000))
    return [draws[249],draws[9749]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--status',type=Path,required=True)
    parser.add_argument('--closed-review',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    report = dict(passed=False,confirmationPassed=False,promotion=False)
    try:
        plan = read(args.plan)
        status = read(args.status)
        job = next(j for j in status['jobs'] if j['id']==plan['id'])
        assert job['status']=='completed' and job['exitCode']==0 and job['processPresent'] is False
        assert datetime.fromisoformat(status['checkedAt']) >= datetime.fromisoformat(job['completedAt'])
        out = ROOT/plan['output']
        progress = read(out/'progress.json')
        assert progress['status']=='complete; review required; no automatic confirmation'
        assert not progress['activeGame'] and not progress['pendingGame']
        assert not any(progress[k] for k in ('promotion','confirmationPassed','oldConfirmationResumed'))
        review = read(args.closed_review)
        assert review['passed'] and review['fetchedProgress']==progress
        assert review['closedGames']==56 and review['strengthGames']==48
        for name,digest in review['inputHashes'].items():
            assert sha(ROOT/name)==digest,name
        assert read(out/'protocol.json')==plan
        frozen = read(out/'frozen-candidate.json')
        assert frozen['protocolSha256']==sha(args.plan)
        assert frozen['candidateFiles']==plan['expectedFilesSha256']
        local_pins,remote_pins = [],[]
        for name,digest in plan['expectedFilesSha256'].items():
            if (ROOT/name).exists():
                assert sha(ROOT/name)==digest,name
                local_pins.append(name)
            else: remote_pins.append(name)
        expected = []
        opponents = list(plan['opponents'])
        for stage in plan['stageOrder']:
            for pair in range(plan[stage]['gamesPerOpponent']//2):
                for name in opponents[pair%len(opponents):]+opponents[:pair%len(opponents)]:
                    seed = plan['opponents'][name][stage+'SeedStart']+pair
                    expected.extend((stage,name,seed,color) for color in ('black','white'))
        attempts = progress['attempts']
        keys = [(a['stage'],a['opponent'],a['seed'],a['color']) for a in attempts]
        assert keys==expected and len(keys)==len(set(keys))==56
        assert {p.name for p in (out/'matches').iterdir()} == {
            f'{stage}-{name}-{seed}-{color}' for stage,name,seed,color in expected}
        assert all(a['status']=='completed' and a['returncode']==0 for a in attempts)
        records = review['records']
        assert [(r['stage'],r['opponent'],r['seed'],r['color']) for r in records]==expected
        totals = {}
        for stage in plan['stageOrder']:
            stage_data = read(out/(stage+'-summary.json'))
            for name in opponents:
                games = stage_data['games'][name]
                audits = stage_data['audits'][name]
                selected = [r for r in records if r['stage']==stage and r['opponent']==name]
                assert len(games)==len(audits)==len(selected)==plan[stage]['gamesPerOpponent']
                assert [(g['seed'],g['color'],g['score']) for g in games]==[(r['seed'],r['color'],r['score']) for r in selected]
                assert all(not g['failure'] and g['score'] in (0.,.5,1.) for g in games)
                assert all(a['passed'] and not any(a.get(k) for k in ('candidateForfeits','opponentForfeits','clockAnomalies','protocolErrors')) for a in audits)
                result = stage_data['results'][name]
                assert result==progress['stages'][stage+':'+name]
                scores = [g['score'] for g in games]
                for key,value in dict(games=len(games),points=sum(scores),wins=scores.count(1.),draws=scores.count(.5),
                    losses=scores.count(0.),failures=0,partial=False,cleanAudits=True,
                    pairedBootstrap95=interval(games),candidateEmergencyDecisions=sum(r['emergencies'] for r in selected),
                    idleBudgetActivations=sum(r['activations'] for r in selected),idleBudgetRecoveries=sum(r['recoveries'] for r in selected),
                    screenPassed=stage=='screen' and sum(scores)>=15).items():
                    assert result[key]==value,(stage,name,key)
                totals[stage+':'+name] = result
        eligible = all(totals['screen:'+n]['screenPassed'] for n in opponents)
        goal_screen = totals['screen:incumbent']['points']>=20
        assert progress['advancementEligible']==eligible and progress['incumbent20PointScreen']==goal_screen
        files = [args.plan,args.status,args.closed_review,Path(__file__),out/'progress.json',out/'protocol.json',out/'frozen-candidate.json']
        files += [out/(s+'-summary.json') for s in plan['stageOrder']]
        report.update(passed=True,job=job,games=56,safetyGames=8,strengthGames=48,totals=totals,
            advancementEligible=eligible,incumbent20PointScreen=goal_screen,goalAchieved=False,
            checkedLocalPins=local_pins,remoteRuntimePins=remote_pins,
            hashes={str(p.resolve()):sha(p) for p in files},
            limitations=['One preregistered screen per opponent; no independent replication or confirmation.',
                        'Binary identity was checked by the locked remote runner; absent Linux artifacts were not rehashed locally.',
                        'The user-stopped original100 remains stopped; this report authorizes no new cohort or promotion.'])
    except Exception as error:
        report['error'] = repr(error)
    report['createdAt'] = datetime.now(timezone.utc).isoformat()
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with args.report.open('x') as stream:
        json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','games','advancementEligible','incumbent20PointScreen','error') if k in report}))
    if not report['passed']: raise SystemExit(1)


if __name__ == '__main__': main()
