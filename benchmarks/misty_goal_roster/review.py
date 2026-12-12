"""Independent complete-roster review; never runs a bot or changes a score."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.misty_goal_roster.match import closed_audit, read, save
from benchmarks.misty_goal_roster.opponents import command_root
from benchmarks.misty_goal_roster.study import prerequisites
from benchmarks.misty_validation.contracts import OPPONENTS, command_for, schedule
from benchmarks.misty_arena_terminal.cohort_review import check_admission, sha
from benchmarks.run_misty_resolve_confirmation_thp import paired_interval


def total(games, expected):
    keys = [(g['opponent'], g['seed'], g['color']) for g in games]
    assert len(keys) == len(set(keys)) and set(keys) == set(expected)
    assert len(expected) in (2, 24)
    assert {c for _, _, c in expected} == {'white', 'black'}
    assert all(g['score'] in (0., .5, 1.) and g['failure'] is None for g in games)
    for g in games:
        score = .5 if g['result'] == '1/2-1/2' else float(
            g['result'] == ('1-0' if g['color'] == 'white' else '0-1'))
        assert g['result'] in ('1-0', '0-1', '1/2-1/2') and g['score'] == score
    points = sum(g['score'] for g in games)
    return dict(games=len(games), expectedGames=len(expected), points=points,
        wins=sum(g['score'] == 1 for g in games), draws=sum(g['score'] == .5 for g in games),
        losses=sum(g['score'] == 0 for g in games), failures=0, cleanAudits=True,
        partial=False, pairedBootstrap95=paired_interval(games),
        goalScoreReached=len(expected) == 24 and points >= 18,
        confirmationPassed=False, promotion=False)


def require_all(totals):
    assert set(totals) == set(OPPONENTS)
    return all(t['games'] == t['expectedGames'] == 24 and t['points'] >= 18
               and t['cleanAudits'] and not t['partial'] and t['goalScoreReached']
               for t in totals.values())


def check_record(replay, groups, game, audit, specs, clock):
    result = closed_audit(replay, groups, game, specs, clock)
    assert audit['passed'] and not audit['protocolErrors'] and not audit['clockAnomalies']
    assert audit['candidateForfeits'] == audit['opponentForfeits'] == 0
    assert audit['games'] == 1 and audit['points'] == game['score']
    assert audit['candidateDecisions'] == len(groups[0])
    assert audit['privateContracts'] == result
    assert audit['candidateEmergencyDecisions'] == sum(r.get('source') == 'emergency' for r in groups[0])
    assert audit['opponentEmergencyDecisions'] == sum(r.get('source') == 'emergency' for r in groups[1])
    assert audit['opponentFallbackDecisions'] == sum(bool(r.get('fallback')) for r in groups[1])
    return result


def full(plan):
    target = read(ROOT/plan['targetProtocol']); base = ROOT/target['output']
    assert read(base/'protocol.json') == target
    verify_files(target)
    identity = prerequisites(target)
    assert read(base/'identity.json') == identity
    for name, digest in target['expectedFilesSha256'].items():
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest
    state = read(base/'progress.json')
    assert state['status'] == 'completed; independent review required' and state['active'] is None
    assert not any(state[k] for k in ('goalAchieved', 'defaultChanged', 'confirmationLaunched'))
    runtime = read(ROOT/target['manifest'])
    expected_attempts, all_results, selection = [], {}, None
    all_stage_keys = set()
    for phase in ('safety-short', 'safety-normal', 'screen'):
        expected = schedule(target, phase); closed = read(base/(phase+'-summary.json'))
        games, audits, descriptions = {n:[] for n in OPPONENTS}, {n:[] for n in OPPONENTS}, []
        for name, seed, color in expected:
            label = f'{phase}-{name}-{seed}-{color}'; expected_attempts.append(label)
            folder = base/'matches'/label/'game'; stem = f'{seed}-{color}'
            group = read(folder/'summary.json')['games']; assert len(group) == 1
            game = group[0]
            assert (game['opponent'], game['seed'], game['color']) == (name, seed, color)
            assert game['replay'] == stem+'.json'
            replay = read(folder/game['replay'])
            groups = [[json.loads(s) for s in (folder/(stem+suffix)).read_text().splitlines()]
                      for suffix in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
            assert game['metrics'] == groups[0]
            specs = [target['bots'][n] for n in ('candidate', name)]
            audit = read(folder/'audit.json')
            description = check_record(replay, groups, game, audit, specs, target[phase])
            commands = [command_for(command_root(target, n, spec), spec, runtime, seed+i*1000000,
                        folder/(stem+suffix)) for i,(n,spec,suffix) in enumerate(zip(
                            ('candidate',name), specs, ('-metrics.jsonl','-opponent-metrics.jsonl')))]
            assert read(folder/'commands.json') == (commands if color == 'white' else commands[::-1])
            record = {k:v for k,v in game.items() if k != 'metrics'}
            record['replay'] = str((folder/game['replay']).relative_to(base))
            games[name].append(record); audits[name].append(audit)
            descriptions.append(dict(opponent=name, seed=seed, color=color, score=game['score'],
                                     replay=record['replay'], private=description))
        totals = {}
        for name in OPPONENTS:
            assert games[name] == closed['games'][name] and audits[name] == closed['audits'][name]
            recomputed = total(games[name], [k for k in expected if k[0] == name])
            actual = closed['results'][name]
            for key, value in recomputed.items(): assert actual[key] == value, (name, key)
            assert actual['candidateEmergencyDecisions'] == sum(a['candidateEmergencyDecisions'] for a in audits[name])
            key = phase+':'+name; all_stage_keys.add(key)
            assert state['stages'][key] == actual
            totals[name] = actual
        all_results[phase] = dict(scores=totals, games=descriptions)
        selection = totals
    assert set(state['stages']) == all_stage_keys
    assert [a['id'] for a in state['attempts']] == expected_attempts
    for a in state['attempts']:
        assert a['status'] == 'completed' and a['returncode'] == 0
        assert a['peakProcessTreeRssBytes'] < 6*1024**3
        assert a['elapsedSeconds'] <= target[a['stage']]['maxGameSeconds']+10
        assert a['id'] == f"{a['stage']}-{a['opponent']}-{a['seed']}-{a['color']}"
    admission = check_admission(base, target, expected_attempts)
    passed = require_all(selection); gate = read(base/'gate.json')
    assert gate['completed'] and gate['allOpponentScoreGatesPassed'] == passed
    assert gate['scores'] == selection and state['allOpponentScoreGatesPassed'] == passed
    assert not any(gate[k] for k in ('goalAchieved','confirmationPassed','defaultChanged'))
    return dict(passed=True, allOpponentScoreGatesPassed=passed, stages=all_results,
        gamesReviewed=140, hostAdmission=admission, historicalRuntimeVerified=True,
        candidateChanged=False, goalAchieved=False, confirmationPassed=False, defaultChanged=False)


def contracts(plan):
    from benchmarks.misty_validation.harness import rejected
    target = read(ROOT/plan['targetProtocol']); expected = schedule(target, 'screen')
    games = {n:[] for n in OPPONENTS}
    for name, seed, color in expected:
        win = seed % 4 != 0
        games[name].append(dict(opponent=name, seed=seed, color=color, score=float(win),
            result='1-0' if win == (color == 'white') else '0-1', failure=None))
    totals = {n:total(games[n], [k for k in expected if k[0] == n]) for n in OPPONENTS}
    assert require_all(totals)
    rejected_labels = []
    key = OPPONENTS[0]; keys = [k for k in expected if k[0] == key]
    for label in ('missing', 'duplicate', 'foreign-seed', 'wrong-opponent', 'score', 'failure', 'unknown-result'):
        damaged = deepcopy(games[key])
        if label == 'missing': damaged.pop()
        elif label == 'duplicate': damaged[-1] = damaged[0]
        elif label == 'foreign-seed': damaged[0]['seed'] += 12345
        elif label == 'wrong-opponent': damaged[0]['opponent'] = 'auxiliary'
        elif label == 'score': damaged[0]['score'] = .5
        elif label == 'failure': damaged[0]['failure'] = 'black'
        else: damaged[0]['result'] = '*'
        rejected(lambda:total(damaged, keys)); rejected_labels.append(label)
    partial = deepcopy(totals); partial.pop(key); rejected(lambda:require_all(partial))
    for field, value in [('points',17.5), ('cleanAudits',False), ('partial',True), ('games',23)]:
        bad = deepcopy(totals); bad[key][field] = value; assert not require_all(bad)
    return dict(passed=True, syntheticAccounting=True, rejected=rejected_labels,
        completeRosterRequired=True, newGames=0, strengthEvidence=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--contracts-output', type=Path); args = p.parse_args(); plan = read(args.plan)
    if args.contracts_output:
        assert plan['mode'] == 'contracts'; save(args.contracts_output, contracts(plan)); return
    if plan['mode'] == 'contracts':
        from benchmarks.misty_reachability.local import locked_job
        with locked_job(args.plan) as job:
            folder = job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--contracts-output', job.out/'contracts/audit.json'], 120)
            save(job.out/'gate.json', read(folder/'audit.json'))
        return
    with compute_slot(plan['id']):
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False); save(out/'protocol.json', plan)
        try:
            assert sys.platform == 'linux' and plan['mode'] == 'full'
            for path, digest in plan['hashes'].items(): assert sha(ROOT/path) == digest, path
            assert read(ROOT/plan['prerequisite'])['passed']
            result = full(plan)
            for path, digest in plan['hashes'].items(): assert sha(ROOT/path) == digest, path
            save(out/'audit.json', result)
        except BaseException as exc:
            save(out/'failure.json', dict(passed=False, error=repr(exc))); raise


if __name__ == '__main__':
    main()
