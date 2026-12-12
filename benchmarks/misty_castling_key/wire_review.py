"""Reconstruct closed wire games and independently verify their identities."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_capacity_early.terminal_review import Reader, replay_truth
from benchmarks.misty_tree_capacity.safety import audit


def check_game(spec, replay, rows, summary, recorded, identities, runtime, candidate):
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    replay_truth(replay, spec)
    audit(replay, dict(zip(sides, rows)), dict.fromkeys(sides, 8192), spec)
    assert recorded['passed'] and not recorded['errors'] and not summary['failure']
    assert recorded['summary'] == summary
    score = .5 if replay['result'] == '1/2-1/2' else float(
        replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
    assert (summary['seed'], summary['color'], summary['stage']) == (
        spec['seed'], spec['color'], spec['stage'])
    assert summary['score'] == score and summary['result'] == replay['result']
    assert summary['reason'] == replay['reason'] and summary['plies'] == len(replay['frames'])-1
    assert summary['strengthEvidence'] is False and summary['evidenceHost'] == 'macOS'
    for i, (group, identity) in enumerate(zip(rows, identities)):
        assert group and identity['enabled'] == (i == 0) and not identity['defaultChanged']
        pins = candidate['hashes'] if i == 0 else runtime['nativeModuleHashes']
        assert pins[identity['nativePath']] == identity['nativeSha256'] == sha(identity['nativePath'])
        assert identity['solverSha256'] == sha(identity['solverPath'])
        if i == 0:
            assert pins[identity['solverPath']] == identity['solverSha256']
        else:
            assert Path(identity['solverPath']) == ROOT/'.build/misty-macos-descendant-diagnostic-v1/source/src/fow_chess/cfr/gt_cfr.py'
        for row in group:
            assert row['error'] is None and row['virtualBytes'] == 0
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            assert 'timingProfile' not in row and 'lazyMaterial' not in row
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            cf = row['counterfactualReach']
            assert cf['enabled'] == (i == 0) and 0 <= cf['maxCallSeconds'] <= .1
            assert cf['reachCalls'] == (cf['calls'] if i == 0 else 0)
        assert sum(row['counterfactualReach']['calls'] for row in group) > 0
    measured = dict(decisions=[len(g) for g in rows],
        emergencies=[sum(r['source'] == 'emergency' for r in g) for g in rows],
        maxTreeNodes=[max(r['treeNodes'] for r in g) for g in rows],
        maxKingWorlds=[max((r.get('kingGuard') or {}).get('worlds', 0) for r in g) for g in rows],
        maxNativeCall=[max(r['counterfactualReach']['maxCallSeconds'] for r in g) for g in rows],
        nativeCalls=[sum(r['counterfactualReach']['calls'] for r in g) for g in rows])
    for k, value in measured.items():
        assert recorded[k] == value, k
    return dict(spec=spec, score=score, **measured)


def review(plan):
    reader = Reader()
    target = reader.read(plan['targetProtocol'])
    base = ROOT/target['output']
    progress = reader.read(base/'progress.json')
    assert progress['status'] == 'completed' and progress['activeGame'] is None
    assert reader.read(base/'protocol.json') == target
    assert len(target['games']) == len(progress['attempts']) == progress['completedGames'] == 8
    runtime = reader.read(target['manifest'])
    candidate = reader.read(target['candidateManifest'])
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    games, valid = [], []
    for spec, attempt in zip(target['games'], progress['attempts']):
        label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
        folder = base/label
        assert attempt['id'] == label and attempt['status'] == 'completed'
        assert attempt['returncode'] == 0 and attempt['error'] is None
        assert 0 <= attempt['peakRssBytes'] <= 6*1024**3
        replay = reader.read(folder/'replay.json')
        rows = [[json.loads(line) for line in reader.raw(folder/(role+'.jsonl')).splitlines()]
                for role in ('candidate', 'parent')]
        summary = reader.read(folder/'summary.json')
        recorded = reader.read(folder/'audit.json')
        assert recorded == reader.read(folder/'result.json')
        identities = [reader.read(folder/(role+'-identity.json')) for role in ('candidate', 'parent')]
        commands = []
        for i, role in enumerate(('candidate', 'parent')):
            commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_counterfactual_repair/adapter.py'),
                *(['--reach'] if i == 0 else []), '--build', str(ROOT/target['build']),
                '--runtime', str(ROOT/target['manifest']), '--identity', str(ROOT/target['candidateManifest']),
                '--identity-output', str(folder/(role+'-identity.json')), '--bounded', '--king-guard',
                '--deadline-contract', '--seed', str(spec['seed']+1000000*i),
                '--stockfish', runtime['stockfish'], '--metrics', str(folder/(role+'.jsonl'))])
        assert reader.read(folder/'commands.json') == (commands if spec['color'] == 'white' else commands[::-1])
        data = (replay, rows, summary, recorded, identities)
        games.append(check_game(spec, *data, runtime, candidate))
        valid.append((spec, data))
    # Exercise the newly introduced identity/routing checks on saved data only.
    rejected = []
    spec, data = valid[0]
    for kind in ('native-hash', 'solver-hash', 'flag', 'routing', 'native-residual', 'timing-mix'):
        replay, rows, summary, recorded, identities = deepcopy(data)
        row = next(r for r in rows[0] if r['counterfactualReach']['calls'] > 0)
        if kind == 'native-hash': identities[0]['nativeSha256'] = '0'*64
        elif kind == 'solver-hash': identities[0]['solverSha256'] = '0'*64
        elif kind == 'flag': identities[0]['enabled'] = False
        elif kind == 'routing': row['counterfactualReach']['reachCalls'] = 0
        elif kind == 'native-residual': row['counterfactualReach']['maxCallSeconds'] = .101
        else: row['timingProfile'] = {}
        try:
            check_game(spec, replay, rows, summary, recorded, identities, runtime, candidate)
        except (AssertionError, KeyError, ValueError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corrupt identity/routing accepted: '+kind)
    gate = reader.read(base/'gate.json')
    normal = [g for g in games if g['spec']['stage'] == 'normal']
    assert gate['passed'] and gate['checks'] == dict(allGames=True,
        largerBeliefExercised=any(g['maxKingWorlds'][0] >= 1000 for g in normal),
        largerTreeExercised=any(g['maxTreeNodes'][0] >= 4000 for g in normal))
    assert gate['protocolSha256'] == sha(ROOT/plan['targetProtocol'])
    return dict(passed=True, completedAt=datetime.now(timezone.utc).isoformat(),
        games=games, identityCorruptionsRejected=rejected, inputHashes=reader.hashes,
        sourcePins=len(target['hashes']), newGames=0, strengthEvidence=False,
        linuxValidated=False, goalComplete=False, defaultChanged=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--review', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.review:
        save(args.output/'result.json', review(plan))
        return
    target = json.loads((ROOT/plan['targetProtocol']).read_text())
    assert json.loads((ROOT/target['output']/'progress.json').read_text())['status'] == 'completed'
    with locked_job(args.plan) as job:
        folder = job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
            '--review', '--output', job.out/'review'], 120)
        result = json.loads((folder/'result.json').read_text())
        assert result['passed']
        save(job.out/'gate.json', result)


if __name__ == '__main__':
    main()
