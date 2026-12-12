"""Reconstruct closed safety evidence independently of the runner's result flag."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_capacity_early.terminal_review import replay_truth


def read(path):
    return json.loads(Path(path).read_text())


def check(values, spec, strength=False):
    replay, groups, summary, recorded = values
    replay_truth(replay, spec)
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    startup = audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
    result = replay['result']
    score = .5 if result == '1/2-1/2' else float(result == ('1-0' if spec['color'] == 'white' else '0-1'))
    assert summary['result'] == result and summary['score'] == score
    assert summary['failure'] is None and summary['reason'] == replay['reason']
    assert summary['plies'] == len(replay['frames'])-1
    assert summary['strengthEvidence'] == strength
    assert all(summary[k] == spec[k] for k in ('seed', 'color', 'stage'))
    assert 0 <= summary['seconds'] <= spec['wallSeconds']
    for i, group in enumerate(groups):
        assert group
        cap = 32
        for row in group:
            assert row['virtualBytes'] == 0 and row['currentWorlds'] <= 262144
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert len(set(row['roots'])) == len(row['roots']) <= min(cap, row['currentWorlds'])
            if row['source'] in ('search', 'search_checkpoint'):
                assert len(row['roots']) == min(cap, row['currentWorlds'])
            assert row['catastropheShortcircuit']['enabled']
            order = row['seededTransfer']
            assert order['enabled'] == (i == 0)
            assert 0 <= order['reorderedBefore'] <= order['reorderedAfter']
            assert order['reorderedThisTurn'] == order['reorderedAfter']-order['reorderedBefore']
            if i == 1:
                assert order['reorderedAfter'] == 0
            if row['error'] is not None:
                assert row['source'] in ('emergency', 'search_checkpoint')
                assert not row['error'].startswith('search integrity:')
    rebuilt = dict(passed=True, errors=[], summary=summary, startup=startup,
        decisions=[len(g) for g in groups],
        reorderedTransferDecisions=sum(r['seededTransfer']['reorderedThisTurn'] > 0 for r in groups[0]),
        nonemptyEmergencies=[sum(r['source'] == 'emergency' and r['currentWorlds'] > 0 for r in g) for g in groups],
        emergencies=[sum(r['source'] == 'emergency' for r in g) for g in groups],
        incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in groups],
        ordinaryPrivateHistory=True, rerooted=False, strengthEvidence=strength)
    if strength:
        assert summary['evidenceHost'] == 'macOS' and not summary['linuxValidated']
        rebuilt.update(linuxValidated=False, evidenceHost='macOS')
    assert rebuilt == recorded
    return rebuilt


def private_roots(replay, groups, color):
    from referee import FowBoard, observation
    sides = [color, 'black' if color == 'white' else 'white']
    checked = 0
    for side, rows in zip(sides, groups):
        for row in rows:
            expected = replay['frames'][row['ply']][side]
            for fen in row['roots']:
                board = FowBoard(fen)
                assert board.turn == (side == 'white')
                assert observation(board, side == 'white') == expected
                checked += 1
    return checked


def corruptions(values, spec, strength=False):
    rejected = []
    for kind in ('score', 'view', 'move', 'clock', 'forfeit', 'flag',
                 'root-count', 'decision-count', 'cancelled-guard', 'tree-cap'):
        replay, groups, summary, recorded = deepcopy(values)
        if kind == 'score':
            summary['score'] = .5 if summary['score'] != .5 else 0.
        elif kind == 'view':
            replay['frames'][1]['white'] = '?'*64
        elif kind == 'move':
            groups[0][0]['move'] = 'a1a8'
        elif kind == 'clock':
            groups[0][0]['budgetSeconds'] += 1
        elif kind == 'forfeit':
            summary['failure'] = 'white'
        elif kind == 'flag':
            groups[0][0]['seededTransfer']['enabled'] = False
        elif kind == 'root-count':
            row = next(r for r in groups[0] if r['roots'])
            row['roots'] = [row['roots'][0]]*33
        elif kind == 'decision-count':
            recorded['decisions'][0] += 1
        elif kind == 'tree-cap':
            groups[0][0]['treeNodes'] = 8193
        else:
            guard = next(g for r in groups[0] for g in r['guards'])
            guard.update(completed=False, output='a1a8')
        try:
            check([replay, groups, summary, recorded], spec, strength)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corruption accepted: '+kind)
    return rejected


def review(plan):
    target_path = ROOT/plan['targetProtocol']
    target = read(target_path)
    base = ROOT/target['output']
    progress = read(base/'progress.json')
    state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
    assert state['status'] == progress['status'] == 'completed' and state['returncode'] == 0
    assert state['planSha256'] == sha(target_path) and progress['active'] is None
    assert read(base/'protocol.json') == target
    specs = target['games']
    assert len(specs) == 8
    labels = [f"{s['stage']}-{s['seed']}-{s['color']}" for s in specs]
    assert [a['id'] for a in progress['attempts']] == labels
    for a, spec in zip(progress['attempts'], specs, strict=True):
        assert a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
        assert 0 <= a['peakRssBytes'] < 6*1024**3
        assert 0 <= a['seconds'] <= spec['wallSeconds']+2
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    runtime = read(ROOT/target['manifest'])
    for name, digest in runtime['nativeModuleHashes'].items():
        assert sha(name) == digest, name
    for key in ('prerequisite', 'completionReview'):
        assert read(ROOT/target[key])['passed']
    gate = read(base/'gate.json')
    assert gate['protocolSha256'] == sha(target_path)
    assert gate['integrityPassed'] and gate['sourcePins'] == len(target['hashes'])
    games, controls = [], []
    for i, spec in enumerate(specs):
        folder = base/labels[i]
        paths = [folder/(role+'.jsonl') for role in ('candidate', 'parent')]
        groups = [[json.loads(line) for line in p.read_text().splitlines()] for p in paths]
        values = [read(folder/'replay.json'), groups, read(folder/'summary.json'), read(folder/'audit.json')]
        checked = check(values, spec)
        assert checked == read(folder/'result.json')
        roots_checked = private_roots(values[0], groups, spec['color'])
        commands = []
        for j, arm in enumerate(('candidate', 'parent')):
            config = folder/(arm+'-runtime.json')
            assert read(config) == dict(arms=dict(combined=dict(build=target['build'] if j == 0 else target['parentBuild'], combined=True)))
            commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_transfer_order/local_wire.py'),
                *(['--seeded-transfer'] if j == 0 else []), '--correctness-plan', str(config),
                '--correctness-arm', 'combined', *target['baseFlags'], '--seed', str(spec['seed']+1000000*j),
                '--stockfish', runtime['stockfish'], '--metrics', str(paths[j])])
        assert read(folder/'commands.json') == (commands if spec['color'] == 'white' else commands[::-1])
        if i < 2:
            controls.append(corruptions(values, spec))
        games.append(dict(spec=spec, result=checked, privateRootsChecked=roots_checked,
            inputHashes={p.name: sha(p) for p in [*paths, folder/'replay.json', folder/'commands.json', folder/'summary.json']}))
    assert gate['games'] == [g['result'] for g in games]
    normal = [g['result'] for g in games if g['spec']['stage'] == 'normal']
    eligible = (all(g['reorderedTransferDecisions'] > 0 for g in normal)
                and not any(g['result']['nonemptyEmergencies'][0] for g in games))
    assert gate['passed'] == eligible
    return dict(passed=True, targetGatePassed=eligible, games=games, corruptionControls=controls,
        sourcePins=len(target['hashes']), privateRootsChecked=sum(g['privateRootsChecked'] for g in games),
        safetyPoints=sum(g['result']['summary']['score'] for g in games),
        newGames=0, strengthEvidence=False, linuxValidated=False, goalComplete=False, defaultChanged=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    with locked_job(args.plan) as job:
        result = review(job.plan)
        result['protocolSha256'] = sha(args.plan)
        save(job.out/'gate.json', result)


if __name__ == '__main__':
    main()
