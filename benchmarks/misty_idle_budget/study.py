"""Eight safety games, then complete two fresh24-game screens; no confirmation."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_v1_opponents.study import summarize as old_summary


def schedule(plan, stage):
    names = list(plan['opponents'])
    items = []
    for i in range(plan[stage]['gamesPerOpponent']//2):
        for name in names[i%len(names):]+names[:i%len(names)]:
            seed = plan['opponents'][name][stage+'SeedStart']+i
            items.extend((name,seed,color) for color in ('black','white'))
    return items


def summarize(games,audits,attempts,expected):
    result = old_summary(games,audits,attempts,expected)
    result.pop('favorableForProvisionalV1')
    result.update(idleBudgetActivations=sum(a.get('idleBudgetActivations',0) for a in audits),
                  idleBudgetRecoveries=sum(a.get('idleBudgetRecoveries',0) for a in audits))
    result['screenPassed'] = expected == 24 and not result['partial'] and result['cleanAudits'] and result['points'] >= 15
    return result


def harness_checks(plan):
    from benchmarks.misty_idle_budget.match import audit_idle
    schedules = [schedule(plan,stage) for stage in plan['stageOrder']]
    assert [len(s) for s in schedules] == [4,4,48]
    all_games = [g for s in schedules for g in s]
    assert len(all_games) == len(set(all_games)) == 56
    for stage in plan['stageOrder']:
        for name in plan['opponents']:
            group = [g for g in schedule(plan,stage) if g[0] == name]
            assert len(group) == plan[stage]['gamesPerOpponent']
            assert [g[2] for g in group] == ['black','white']*(len(group)//2)
    games = [dict(opponent='parent',seed=i,color=c,score=1. if i < 8 else 0.,failure=None)
             for i in range(12) for c in ('black','white')]
    audits = [dict(passed=True) for _ in games]
    attempts = [dict(returncode=0) for _ in games]
    assert summarize(games,audits,attempts,24)['screenPassed']
    assert not summarize(games[:-1],audits[:-1],attempts[:-1],24)['screenPassed']
    for side in ('black','white'):
        bad = deepcopy(games);bad[0]['failure'] = side
        assert not summarize(bad,audits,attempts,24)['screenPassed']
    try: summarize(games+[games[0]],audits,attempts,24)
    except ValueError: pass
    else: raise AssertionError('Duplicate scored game accepted')
    # Valid synthetic activation, then independent corruptions of its contract.
    good = dict(currentWorlds=3,enumerationComplete=False,budgetSeconds=5.,beliefSeconds=2.,
        idleBeliefBudget=dict(initialWorlds=0,initialComplete=False,extraSlices=4,extraSeconds=1.,
            recovered=True,finalWorlds=3,finalComplete=False,searchReserveSeconds=1.))
    assert audit_idle(good) == (1,1)
    rejected = []
    for field,value in [('initialWorlds',2),('initialComplete',True),('searchReserveSeconds',0.),
                        ('finalWorlds',4),('recovered',False),('extraSeconds',float('nan'))]:
        bad = deepcopy(good);bad['idleBeliefBudget'][field] = value
        try: audit_idle(bad)
        except AssertionError: rejected.append(field)
        else: raise AssertionError('Corrupt idle telemetry accepted: '+field)
    bad = deepcopy(good);bad['beliefSeconds'] = 4.8
    try: audit_idle(bad)
    except AssertionError: rejected.append('search_reserve_spent')
    else: raise AssertionError('Search reserve violation accepted')
    return dict(passed=True,scheduledGames=56,corruptionsRejected=rejected,
                incompleteRejected=True,duplicateRejected=True,bothSideForfeitsRejected=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress = dict(status='waiting',stages={},attempts=[],activeGame=None,pendingGame=None,
                    promotion=False,confirmationPassed=False,oldConfirmationResumed=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['afterJob'])
            parity = json.loads((ROOT/plan['parityGate']).read_text())
            assert parity['passed'] and parity['groups'] == 2 and parity['processes'] == 6
            assert json.loads((ROOT/plan['preflightSummary']).read_text())['passed']
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            identity = json.loads((ROOT/plan['frozenParent']).read_text())
            assert identity['manifestSha256'] == sha(ROOT/plan['manifest'])
            assert identity['flags'] == plan['bots']['parent']['flags']
            assert plan['bots']['candidate']['flags'] == identity['flags']+['--idle-belief-budget']
            def provenance():
                verify_files(plan);verify_files(manifest)
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            provenance()
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'frozen-candidate.json',dict(protocolSha256=sha(args.plan),manifest=manifest,
                 parentIdentitySha256=sha(ROOT/plan['frozenParent']),flags=plan['bots']['candidate']['flags'],
                 candidateFiles=plan['expectedFilesSha256'],nativeChanged=False))
            save(out/'harness-checks.json',harness_checks(plan))
            admission = HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            for stage in plan['stageOrder']:
                games = {n:[] for n in plan['opponents']}
                audits = {n:[] for n in plan['opponents']}
                attempts = {n:[] for n in plan['opponents']}
                spec = plan[stage]
                def record():
                    totals = {n:summarize(games[n],audits[n],attempts[n],spec['gamesPerOpponent']) for n in plan['opponents']}
                    save(out/(stage+'-summary.json'),dict(results=totals,games=games,audits=audits))
                    for name,row in totals.items(): progress['stages'][stage+':'+name] = row
                    checkpoint(admissionSecondsCharged=admission.waited)
                    return totals
                record()
                for name,seed,color in schedule(plan,stage):
                    provenance();hardware_gate()
                    label = f'{stage}-{name}-{seed}-{color}'
                    checkpoint(status='waiting for host readiness',activeGame=None,
                               pendingGame=dict(stage=stage,opponent=name,seed=seed,color=color))
                    admission.wait(label)
                    attempt = dict(stage=stage,opponent=name,seed=seed,color=color,status='running')
                    attempts[name].append(attempt);progress['attempts'].append(attempt)
                    checkpoint(status=stage,activeGame=attempt,pendingGame=None)
                    folder = out/'matches'/label
                    execution = run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                        '--mode','off','--',manifest['python'],ROOT/'benchmarks/misty_idle_budget/match.py',
                        '--plan',args.plan.resolve(),'--opponent',name,'--stage',stage,
                        '--seed',seed,'--color',color,'--output',folder/'game'],folder,0,
                        timeout=spec['maxGameSeconds'],slot_fd=slot)
                    attempt.update(status='completed' if execution['returncode'] == 0 else 'failed',returncode=execution['returncode'])
                    checkpoint()
                    if (folder/'game/summary.json').exists() and (folder/'game/audit.json').exists():
                        game = json.loads((folder/'game/summary.json').read_text())['games'][0]
                        audit = json.loads((folder/'game/audit.json').read_text())
                        game['replay'] = str((folder/'game'/game['replay']).relative_to(out))
                        games[name].append(game);audits[name].append(audit)
                    totals = record()
                    assert execution['returncode'] == 0 and totals[name]['cleanAudits'], 'Preserved failure; stop for review'
                    assert execution['peakProcessTreeRssBytes'] < plan['resources']['aggregateRssGateGiB']*1024**3, 'Preserved memory gate failure'
                    checkpoint(activeGame=None)
                    print(stage,name,json.dumps(totals[name]),flush=True)
                assert all(not r['partial'] and r['cleanAudits'] for r in totals.values())
            provenance()
            checkpoint(status='complete; review required; no automatic confirmation',
                advancementEligible=all(r['screenPassed'] for r in totals.values()),
                incumbent20PointScreen=totals['incumbent']['points'] >= 20)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error))
        raise


if __name__ == '__main__': main()
