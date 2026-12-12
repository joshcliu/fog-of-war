"""Closed Linux cohort audit; referee truth is used only after decisions."""
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import assess
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_time_allocation.audit import audit as decision_audit


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_game(replay, groups, game, recorded, spec):
    assert game['failure'] is None and recorded['passed']
    replay_truth(replay, spec)
    color = game['color']; other = 'black' if color == 'white' else 'white'
    result = decision_audit(replay, dict(zip((color, other), groups)),
                            dict.fromkeys((color, other)), spec)
    expected_score = .5 if replay['result'] == '1/2-1/2' else float(
        replay['result'] == ('1-0' if color == 'white' else '0-1'))
    assert game['score'] == expected_score
    assert game['result'] == replay['result'] and game['reason'] == replay['reason']
    assert game['plies'] == len(replay['frames'])-1
    assert recorded['points'] == expected_score and recorded['games'] == 1
    assert not recorded['protocolErrors'] and not recorded['clockAnomalies']
    assert recorded['candidateForfeits'] == recorded['opponentForfeits'] == 0
    assert recorded['candidateEmergencyDecisions'] == result['sides'][color]['emergencies']
    assert recorded['opponentEmergencyDecisions'] == result['sides'][other]['emergencies']
    assert recorded['candidateDecisions'] == len(groups[0])
    for index, (side, rows) in enumerate(zip((color, other), groups)):
        assert rows and all(row['arenaTerminal'] is (index == 0) for row in rows)
        assert all(row['error'] is None for row in rows)
        assert all(len(row['roots']) <= 32 and row['currentWorlds'] <= 262144 for row in rows)
        text = replay['privateDiagnostics'][side].splitlines()
        starts = [json.loads(s.removeprefix('FOWSTART ')) for s in text if s.startswith('FOWSTART ')]
        assert starts == [dict(seed=game['seed']+1000000*index,
                               side=side[0], arenaTerminal=index == 0)]
        compact = [json.loads(s.removeprefix('FOWD ')) for s in text if s.startswith('FOWD ')]
        expected = [dict(p=r['ply'], m=r['move'], s=r['source'], w=r['currentWorlds'],
            c=r['enumerationComplete'], t=r['truncated'], i=r['iterations'], n=r['treeNodes'],
            r=len(r['roots']), a=int(index == 0), ms=round(1000*r['decisionSeconds']),
            e=bool(r['error'])) for r in rows]
        assert compact == expected
    return dict(seed=game['seed'], color=color, points=expected_score, plies=game['plies'],
                candidate=result['sides'][color], parent=result['sides'][other])


def load_game(base, phase, seed, color):
    stem = f'{seed}-{color}'; folder = base/f'{phase}-{stem}'/'game'
    replay = read(folder/(stem+'.json'))
    groups = [[json.loads(s) for s in (folder/(stem+suffix+'-metrics.jsonl')).read_text().splitlines()]
              for suffix in ('', '-opponent')]
    summary = read(folder/'summary.json'); assert len(summary['games']) == 1
    game = summary['games'][0]; assert (game['seed'], game['color']) == (seed, color)
    assert game['metrics'] == groups[0]
    return replay, groups, game, read(folder/'audit.json')


def corruption_contracts(values, spec):
    check_game(*values, spec)
    rejected = []
    for kind in ('score', 'view', 'move', 'outcome', 'forfeit', 'flag', 'clock', 'stderr', 'audit-count'):
        replay, groups, game, recorded = deepcopy(values)
        if kind == 'score': game['score'] = .5 if game['score'] != .5 else 0.
        elif kind == 'view': replay['frames'][1]['white'] = '?'*64
        elif kind == 'move': replay['frames'][1]['move'] = 'a1a8'
        elif kind == 'outcome': replay['result'] = '*' 
        elif kind == 'forfeit': game['failure'] = 'white'
        elif kind == 'flag': groups[0][0]['arenaTerminal'] = False
        elif kind == 'clock': groups[0][0]['budgetSeconds'] += 1.
        elif kind == 'stderr': replay['privateDiagnostics'][game['color']] = ''
        else: recorded['candidateEmergencyDecisions'] += 1
        try:
            check_game(replay, groups, game, recorded, spec)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corrupt closed game accepted: '+kind)
    return rejected


def check_admission(base, target, expected_labels):
    spec = target['hostAdmission']; cpus = target['resources']['cpuAffinity']
    assert {f.stem for f in (base/'host-admission').glob('*.jsonl')} == set(expected_labels)
    elapsed = 0.
    for label in expected_labels:
        rows = [json.loads(s) for s in (base/'host-admission'/(label+'.jsonl')).read_text().splitlines()]
        count = 0
        for index, row in enumerate(rows):
            before, after = deepcopy(row['before']), deepcopy(row['after'])
            for sample in (before, after):
                sample['ticks'] = {int(k):v for k,v in sample['ticks'].items()}
            actual = assess(before, after, cpus, 256, spec)
            for key in ('eligible', 'checks', 'load1', 'cpuPressure', 'memoryPressure'):
                assert actual[key] == row[key]
            assert actual['idleByCpu'] == {int(k):v for k,v in row['idleByCpu'].items()}
            seconds = (datetime.fromisoformat(after['at'])-datetime.fromisoformat(before['at'])).total_seconds()
            assert seconds >= spec['sampleSeconds']-.1
            count = count+1 if actual['eligible'] else 0
            assert row['consecutive'] == count
            assert count < spec['consecutiveSamples'] or index == len(rows)-1
        assert count == spec['consecutiveSamples']
        assert rows[-1]['elapsedSeconds'] <= spec['maximumWaitPerGateSeconds']+1
        elapsed += rows[-1]['elapsedSeconds']
    assert elapsed <= spec['maximumTotalWaitSeconds']+1
    return dict(gates=len(expected_labels), waitedSeconds=elapsed)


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
    for name, digest in manifest['hashes'].items():
        assert sha(ROOT/name) == digest, name  # Full audit must run on Sketch5.
    assert not manifest['defaultEnabled']
    assert sha(ROOT/target['parentArchive']) == target['parentSha256']
    preflight = read(base/'preflight.json')
    assert preflight['passed'] and preflight['reachCases'] == 36 and preflight['seedOnce']['passed']
    for index in range(len(target['cases'])):
        parent = read(base/f'turn-parent-{index}/result.json')
        off = read(base/f'turn-off-{index}/result.json')
        assert parent['fingerprint'] == off['fingerprint']
    assert read(base/'native-parent-0/result.json')['fingerprint'] == read(base/'native-off-0/result.json')['fingerprint']
    native_hashes = {v for k,v in manifest['hashes'].items() if k.endswith('.so')}
    for f in base.glob('*/result.json'):
        result = read(f)
        assert result['passed']
        if 'nativeSha256' in result:
            assert result['nativeSha256'] in native_hashes
    expected = ['build', 'native-parent-0', 'native-off-0', 'native-on-0', 'arithmetic-on-0']
    turns = [f'turn-{arm}-{i}' for i in range(len(target['cases'])) for arm in ('parent','off','on')]
    expected += turns
    games = []; scores = {}; contracts = []
    game_plan = read(base/'game-plan.json'); runtime = read(ROOT/target['manifest'])
    from benchmarks.misty_v1_opponents.match import command_for
    ledger = []
    for phase, count, first in (('smoke',8,target['safetySeed']), ('screen',24,target['screenSeed'])):
        stage = []
        for seed in range(first, first+count//2):
            for color in ('white','black'):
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
    for a in progress['attempts']:
        assert a['status'] == 'completed' and a['returncode'] == 0
        assert a['peakProcessTreeRssBytes'] < 6*1024**3
        limit = target['buildSeconds'] if a['id']=='build' else target['gameSeconds'] if a['id'].startswith(('smoke-', 'screen-')) else 300
        assert a['elapsedSeconds'] <= limit+10
    assert read(base/'games.json') == ledger
    gate = read(base/'gate.json'); advanced = scores['screen']['points'] >= 15
    assert gate['passed'] == advanced and gate['completed'] and gate['stages'] == scores
    assert not gate['defaultChanged'] and not gate['uploaded'] and not gate['confirmationLaunched']
    admission = check_admission(base, target, turns+[a for a in expected if a.startswith(('smoke-','screen-'))])
    return dict(passed=True, scores=scores, advanced=advanced, games=games,
        hostAdmission=admission, corruptionContracts=contracts, actualRuntimeHashesVerified=True,
        goalAchieved=False, confirmationLaunched=False, defaultChanged=False)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    with compute_slot(plan['id']):
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        def save(name, value):
            (out/name).write_text(json.dumps(value, indent=2)+'\n')
        save('protocol.json', plan)
        try:
            for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name
            if plan['mode'] == 'fixture-contracts':
                target = read(ROOT/plan['targetProtocol']); base = ROOT/target['output']
                result = dict(passed=True, fixtures=[dict(stage=phase, rejected=corruption_contracts(
                    load_game(base, phase, target[key], 'white'), target[phase]))
                    for phase,key in (('smoke','safetySeed'), ('screen','screenSeed'))],
                    newGames=0, fullCohortAudited=False)
            else:
                assert plan['mode'] == 'full' and sys.platform == 'linux'
                result = full_review(plan)
            for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name
            save('audit.json', result)
        except BaseException as exc:
            save('failure.json', dict(passed=False, error=repr(exc))); raise


if __name__ == '__main__':
    main()
