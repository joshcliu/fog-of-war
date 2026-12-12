"""Independent closed-cohort audit; no bot decisions or new games are run."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_arena_terminal.cohort_review import (
    check_admission, load_game, read, replay_truth, sha, decision_audit,
)
from benchmarks.misty_idle_budget.match import audit_idle


def check_game(replay, groups, game, recorded, spec):
    assert game['failure'] is None and recorded['passed']
    replay_truth(replay, spec)
    color = game['color']; other = 'black' if color == 'white' else 'white'
    result = decision_audit(replay, dict(zip((color, other), groups)),
                            dict.fromkeys((color, other)), spec)
    score = .5 if replay['result'] == '1/2-1/2' else float(
        replay['result'] == ('1-0' if color == 'white' else '0-1'))
    assert game['score'] == recorded['points'] == score and recorded['games'] == 1
    assert game['result'] == replay['result'] and game['reason'] == replay['reason']
    assert game['plies'] == len(replay['frames'])-1
    assert not recorded['protocolErrors'] and not recorded['clockAnomalies']
    assert recorded['candidateForfeits'] == recorded['opponentForfeits'] == 0
    assert recorded['candidateEmergencyDecisions'] == result['sides'][color]['emergencies']
    assert recorded['opponentEmergencyDecisions'] == result['sides'][other]['emergencies']
    assert recorded['candidateDecisions'] == len(groups[0])
    descriptions = {}
    for index, (role, rows) in enumerate(zip(('candidate', 'parent'), groups)):
        counts = Counter(); idle = [0, 0]; seconds = Counter()
        assert rows
        for row in rows:
            assert bool(row.get('catastropheShortcircuit', {}).get('enabled')) == (index == 0)
            assert row['error'] is None
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            assert row['treeNodes'] <= 8192
            activated, recovered = audit_idle(row)
            idle[0] += activated; idle[1] += recovered
            counts['decisions'] += 1; counts['source:'+row['source']] += 1
            counts['empty'] += int(row['currentWorlds'] == 0)
            counts['complete'] += int(row['enumerationComplete'])
            counts['truncated'] += int(row['truncated'])
            counts['guardIncomplete'] += int(row['guardIncomplete'])
            counts['searchInterrupted'] += int(row['searchInterrupted'])
            counts['retainedCommitUsed'] += int(row['retainedCommitUsed'])
            seconds['decision'] += row['decisionSeconds']
            for guard in row['guards']:
                name = guard['name']
                counts[name+(':completed' if guard['completed'] else ':expired')] += 1
                counts[name+':redirected'] += int(guard['input'] != guard['output'])
                seconds[name] += guard['seconds']
                assert guard['completed'] or guard['input'] == guard['output']
        prefix = f"{game['seed']}-{color}"+('' if index == 0 else '-opponent')
        saved = [x for x in recorded['idleContracts'] if x['file'] == prefix+'-metrics.jsonl']
        assert saved == [dict(file=prefix+'-metrics.jsonl', decisions=len(rows),
                              activations=idle[0], recoveries=idle[1])]
        descriptions[role] = dict(counts=dict(counts), seconds=dict(seconds),
                                   idleActivations=idle[0], idleRecoveries=idle[1])
    return dict(seed=game['seed'], color=color, points=score, plies=game['plies'],
                candidate=result['sides'][color], parent=result['sides'][other],
                descriptive=descriptions)


def corruption_contracts(values, spec):
    check_game(*values, spec)
    rejected = []
    for kind in ('score', 'view', 'move', 'outcome', 'forfeit', 'flag', 'clock',
                 'idle-count', 'audit-count', 'cancelled-guard', 'tree-cap'):
        replay, groups, game, recorded = deepcopy(values)
        if kind == 'score': game['score'] = .5 if game['score'] != .5 else 0.
        elif kind == 'view': replay['frames'][1]['white'] = '?'*64
        elif kind == 'move': replay['frames'][1]['move'] = 'a1a8'
        elif kind == 'outcome': replay['result'] = '*'
        elif kind == 'forfeit': game['failure'] = 'white'
        elif kind == 'flag': groups[0][0]['catastropheShortcircuit']['enabled'] = False
        elif kind == 'clock': groups[0][0]['budgetSeconds'] += 1.
        elif kind == 'idle-count': recorded['idleContracts'][0]['activations'] += 1
        elif kind == 'audit-count': recorded['candidateEmergencyDecisions'] += 1
        elif kind == 'tree-cap': groups[0][0]['treeNodes'] = 8193
        else:
            guard = next(g for row in groups[0] for g in row['guards'])
            guard.update(completed=False, output='a1a8')
        try:
            check_game(replay, groups, game, recorded, spec)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corrupted closed game accepted: '+kind)
    return rejected


def preflight_review(base, target):
    expected, groups = [], []
    for index, spec in enumerate(target['cases']):
        arms = ('parent', 'off', 'on') if spec['iterations'] is not None else (
            ('parent', 'on') if index % 2 == 0 else ('on', 'parent'))
        probes = []
        for arm in arms:
            label = f'controller-{index}-{arm}'; expected.append(label)
            probe = read(base/label/'result.json')
            assert probe['passed'] and probe['arm'] == arm and not probe['strengthEvidence']
            assert probe['rerootedDiagnostic']
            row = probe['decision']
            assert bool(row.get('catastropheShortcircuit', {}).get('enabled')) == (arm == 'on')
            assert row['kingGuard']['completed'] and row['error'] is None
            assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
            assert row['snapshot'] == probe['before']['snapshot']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            if spec['iterations'] is not None:
                assert row['iterations'] == spec['iterations'] and not row['searchInterrupted']
            probes.append(probe)
        assert all(p['before'] == probes[0]['before'] for p in probes)
        assert all(p['fingerprint']['roots'] == probes[0]['fingerprint']['roots'] for p in probes)
        if spec['iterations'] is not None:
            assert all(p['fingerprint'] == probes[0]['fingerprint'] for p in probes)
        groups.append(dict(index=index, arms=list(arms),
                           seconds=[p['decision']['decisionSeconds'] for p in probes]))
    assert read(base/'preflight.json') == dict(passed=True, cases=groups, strengthEvidence=False)
    return expected


def full_review(plan):
    target = read(ROOT/plan['targetProtocol']); base = ROOT/target['output']
    assert read(base/'protocol.json') == target
    progress = read(base/'progress.json')
    assert progress['status'] == 'completed; candidate not promoted' and progress['active'] is None
    for name, digest in target['expectedFilesSha256'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    manifest = read(base/'manifest.json')
    for name, digest in manifest['hashes'].items(): assert sha(ROOT/name) == digest, name
    assert not manifest['defaultEnabled'] and manifest['changedSourceFiles'] == []
    assert sha(ROOT/target['parentArchive']) == target['parentSha256']
    expected = preflight_review(base, target)
    game_plan = read(base/'game-plan.json'); runtime = read(ROOT/target['manifest'])
    stockfish = Path(runtime['stockfish']).resolve()
    stockfish_relative = str(stockfish.relative_to(ROOT))
    assert sha(stockfish) == runtime['expectedFilesSha256'][stockfish_relative]
    from benchmarks.misty_v1_opponents.match import command_for
    games, ledger, scores, contracts = [], [], {}, []
    for phase, count, first in (('smoke',8,target['safetySeed']), ('screen',24,target['screenSeed'])):
        stage = []
        for seed in range(first, first+count//2):
            for color in ('white', 'black'):
                label = f'{phase}-{seed}-{color}'; expected.append(label)
                values = load_game(base, phase, seed, color)
                stage.append(check_game(*values, target[phase]))
                ledger.append({k:v for k,v in values[2].items() if k != 'metrics'})
                if seed == first and color == 'white':
                    contracts.append(dict(stage=phase, rejected=corruption_contracts(values, target[phase])))
                folder = base/label/'game'; stem = f'{seed}-{color}'
                commands = [command_for(role, game_plan, runtime, seed+1000000*i,
                    folder/(stem+('' if i == 0 else '-opponent')+'-metrics.jsonl'))
                    for i,role in enumerate(('candidate','parent'))]
                assert read(folder/'commands.json') == (commands if color == 'white' else commands[::-1])
        totals = dict(games=len(stage), expectedGames=count, points=sum(g['points'] for g in stage),
            failures=0, partial=False, wins=sum(g['points']==1 for g in stage),
            draws=sum(g['points']==.5 for g in stage), losses=sum(g['points']==0 for g in stage))
        assert totals == progress['stages'][phase]
        scores[phase] = totals; games.extend(dict(stage=phase, **g) for g in stage)
    assert [a['id'] for a in progress['attempts']] == expected
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['peakProcessTreeRssBytes'] < 6*1024**3
        limit = target['gameSeconds'] if attempt['id'].startswith(('smoke-', 'screen-')) else target['probeSeconds']
        assert attempt['elapsedSeconds'] <= limit+10
    assert read(base/'games.json') == ledger
    gate = read(base/'gate.json'); advanced = scores['screen']['points'] >= 15
    assert gate['passed'] == advanced and gate['completed'] and gate['stages'] == scores
    assert not gate['defaultChanged'] and not gate['uploaded'] and not gate['confirmationLaunched']
    assert progress['selected'] == ('catastrophe-shortcircuit' if advanced else None)
    admission = check_admission(base, target, expected)
    aggregate = {}
    for phase in scores:
        aggregate[phase] = {}
        for role in ('candidate', 'parent'):
            rows = [g['descriptive'][role] for g in games if g['stage'] == phase]
            aggregate[phase][role] = dict(
                counts=dict(sum((Counter(r['counts']) for r in rows), Counter())),
                seconds=dict(sum((Counter(r['seconds']) for r in rows), Counter())),
                idleActivations=sum(r['idleActivations'] for r in rows),
                idleRecoveries=sum(r['idleRecoveries'] for r in rows))
    return dict(passed=True, scores=scores, advanced=advanced, games=games, descriptive=aggregate,
        descriptiveLimitation='Different game trajectories; guard totals alone do not establish causality.',
        hostAdmission=admission, corruptionContracts=contracts, actualRuntimeHashesVerified=True,
        goalAchieved=False, confirmationLaunched=False, defaultChanged=False)


def fixtures(plan):
    target = read(ROOT/plan['targetProtocol']); base = ROOT/target['output']
    return dict(passed=True, fixtures=[dict(stage=phase, rejected=corruption_contracts(
        load_game(base, phase, target[key], 'white'), target[phase]))
        for phase,key in (('smoke','safetySeed'), ('screen','screenSeed'))],
        newGames=0, fullCohortAudited=False)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--result-output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.result_output:
        assert plan['mode'] == 'fixture-contracts'
        args.result_output.write_text(json.dumps(fixtures(plan), indent=2)+'\n')
        return
    if plan['mode'] == 'fixture-contracts':
        from benchmarks.misty_reachability.local import locked_job, save
        with locked_job(args.plan) as job:
            folder = job.run('contracts', [job.runtime['pythonPath'], __file__,
                '--plan', args.plan.resolve(), '--result-output',
                job.out/'contracts/audit.json'], plan['processSeconds'])
            result = read(folder/'audit.json'); assert result['passed']
            save(job.out/'audit.json', result)
        return
    with compute_slot(plan['id']):
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        def save(name, value): (out/name).write_text(json.dumps(value, indent=2)+'\n')
        save('protocol.json', plan)
        try:
            for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name
            assert plan['mode'] == 'full' and sys.platform == 'linux'
            assert read(ROOT/plan['prerequisite'])['passed']
            result = full_review(plan)
            for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name
            save('audit.json', result)
        except BaseException as exc:
            save('failure.json', dict(passed=False, error=repr(exc))); raise


if __name__ == '__main__':
    main()
