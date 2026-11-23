"""Independent closed-cohort audit; no bot execution, fitting or new games.

The parent takes the compute slot, freezes this audit, and runs corruption
contracts before the full review. Referee state is used only for postgame audit.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.local_screen import schedule, summarize
from benchmarks.misty_tree_capacity.safety import audit


class Reader:
    def __init__(self):
        self.hashes = {}

    def raw(self, path):
        path = ROOT/path
        data = path.read_bytes()
        self.hashes[str(path)] = hashlib.sha256(data).hexdigest()
        return data

    def read(self, path):
        return json.loads(self.raw(path))


def replay_truth(replay, spec):
    """Reconstruct public and both private frames; check the ending as well."""
    import chess
    from referee import FowBoard, fow_moves, make_frame, outcome, position_key
    board = FowBoard()
    repetitions = Counter({position_key(board): 1})
    frames = replay['frames']
    assert frames and len(frames)-1 <= spec['maxPlies']
    assert frames[0]['clocks'] == [spec['base'], spec['base']]
    for ply, frame in enumerate(frames):
        if ply:
            assert outcome(board, repetitions) is None, 'Game continued after terminal position'
            move = chess.Move.from_uci(frame['move'])
            assert move in fow_moves(board), 'Illegal recorded move'
            board.push(move)
            repetitions[position_key(board)] += 1
        assert frame == make_frame(board, frame['clocks'], frame['move']), 'Frame/private view mismatch'
    terminal = outcome(board, repetitions)
    if terminal is None:
        assert len(frames)-1 == spec['maxPlies']
        terminal = ('1/2-1/2', 'Move limit reached')
    assert (replay['result'], replay['reason']) == terminal, 'Outcome mismatch'


def raw_game(spec, replay, groups, summary, recorded):
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    assert len(groups) == 2 and all(groups)
    replay_truth(replay, spec)
    audit(replay, dict(zip(sides, groups)), dict(zip(sides, [32768, 8192])), spec)
    counts, emergencies, early, optional = [], [], [], []
    for rows in groups:
        counts.append(len(rows))
        emergencies.append(sum(r['source'] == 'emergency' for r in rows))
        early.append(sum(bool(r.get('kingGuard')) and r['kingGuard'].get('completed', False)
                         and r['kingGuard'].get('computedBeforeSearch', False) for r in rows))
        optional.append(sum(r['guardIncomplete'] for r in rows))
        for row in rows:
            assert 'lazyMaterial' not in row and 'timingProfile' not in row
            assert row['virtualBytes'] == 0 and row['error'] is None
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            if row['source'] not in ('book', 'emergency'):
                assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
    activated = sum(r['treeNodes'] > 8192 for r in groups[0])
    assert recorded['passed'] and not recorded['errors']
    assert recorded['decisions'] == counts
    assert recorded['emergencies'] == emergencies
    assert recorded['completeEarlyScans'] == early
    assert recorded['incompleteOptionalGuards'] == optional
    assert recorded['candidateLargeTrees'] == activated
    assert recorded['sideByRole'] == dict(zip(('candidate', 'parent'), sides))
    assert recorded['byRole'] == {role:dict(decisions=n, emergencies=e)
        for role, n, e in zip(('candidate', 'parent'), counts, emergencies)}
    score = .5 if replay['result'] == '1/2-1/2' else float(
        replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
    assert (summary['seed'], summary['color'], summary['stage']) == (spec['seed'], spec['color'], 'screen')
    assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
    assert summary['plies'] == len(replay['frames'])-1 and summary['score'] == score
    assert not summary['failure'] and recorded['summary'] == summary
    assert summary['evidenceHost'] == 'macOS' and summary['linuxValidated'] is False
    return dict(seed=spec['seed'], color=spec['color'], score=score, plies=summary['plies'],
        decisions=counts, emergencies=emergencies, completeEarlyScans=early,
        incompleteOptionalGuards=optional, candidateLargeTrees=activated,
        roleOrder=['candidate', 'parent'])


def load_game(reader, base, spec):
    folder = base/f"screen-{spec['seed']}-{spec['color']}"
    replay = reader.read(folder/'replay.json')
    groups = [[json.loads(line) for line in reader.raw(folder/(role+'.jsonl')).splitlines()]
              for role in ('candidate', 'parent')]
    summary = reader.read(folder/'summary.json')
    recorded = reader.read(folder/'audit.json')
    assert reader.read(folder/'result.json') == recorded
    return replay, groups, summary, recorded


def contracts(reader, target, base):
    """Actual closed games plus corrupt copies; no new chess decisions."""
    specs = schedule(target)[:2]
    inputs = [load_game(reader, base, spec) for spec in specs]
    for spec, values in zip(specs, inputs):
        raw_game(spec, *values)
    def damage(data, kind):
        replay, groups, summary, recorded = data
        row = next(r for r in groups[0] if r['source'] == 'search')
        if kind == 'score': summary['score'] = .5
        elif kind == 'role-counts': recorded['decisions'][0] += 1
        elif kind == 'role-side': recorded['sideByRole']['candidate'] = 'black'
        elif kind == 'mixed-timing': row['timingProfile'] = {}
        elif kind == 'mixed-material': row['lazyMaterial'] = {}
        elif kind == 'late-scan': row['kingGuard']['computedBeforeSearch'] = False
        elif kind == 'tree-overflow': row['treeNodes'] = 32769
        elif kind == 'clock': row['budgetSeconds'] += .5
        elif kind == 'view': replay['frames'][1]['black'] = '?'*64
        elif kind == 'move': replay['frames'][1]['move'] = 'a1a8'
        elif kind == 'outcome': replay['result'] = '0-1'
        elif kind == 'failure': replay['failedSide'] = 'white'
        else: raise ValueError(kind)
    rejected = []
    for kind in ('score', 'role-counts', 'role-side', 'mixed-timing', 'mixed-material',
                 'late-scan', 'tree-overflow', 'clock', 'view', 'move', 'outcome', 'failure'):
        data = deepcopy(inputs[0])
        damage(data, kind)
        try:
            raw_game(specs[0], *data)
        except (AssertionError, KeyError, ValueError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corrupt game accepted: '+kind)
    return dict(passed=True, validClosedGames=2, rejected=rejected, newGames=0)


def review(reader, plan, target, base):
    progress = reader.read(base/'progress.json')
    assert progress['status'] == 'completed'
    assert reader.read(base/'protocol.json') == target
    specs = schedule(target)
    assert [a['id'] for a in progress['attempts']] == ['contracts'] + [
        f"screen-{s['seed']}-{s['color']}" for s in specs]
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0 and attempt['error'] is None
        assert 0 <= attempt['peakRssBytes'] < 6*1024**3
    for name, digest in target['hashes'].items():
        assert hashlib.sha256(reader.raw(Path(name))).hexdigest() == digest, name
        if name.startswith('benchmarks/'):
            assert hashlib.sha256(reader.raw(base/'source-snapshot'/name)).hexdigest() == digest, name
    manifest = reader.read(target['manifest'])
    for name, digest in manifest['nativeModuleHashes'].items():
        assert hashlib.sha256(reader.raw(Path(name))).hexdigest() == digest, name
    overlay = reader.read(target['overlayManifest'])
    for name, digest in overlay['hashes'].items():
        assert hashlib.sha256(reader.raw(Path(name))).hexdigest() == digest, name
    identity = reader.read(base/'candidate-identity.json')
    assert identity['sourcePins'] == target['hashes']
    assert identity['nativeModuleHashes'] == manifest['nativeModuleHashes']
    assert identity['protocolSha256'] == sha(ROOT/plan['targetProtocol'])
    assert identity['overlayManifestSha256'] == sha(ROOT/target['overlayManifest'])
    assert identity['defaultChanged'] is identity['linuxValidated'] is False
    gate = reader.read(base/'gate.json')
    total = summarize(base, specs, progress['attempts'][1:])
    assert total == reader.read(base/'screen-summary.json') == gate['summary']
    assert not total['partial'] and total['cleanAudits'] and total['completedGames'] == 24
    assert total['technicalFailures'] == total['forfeits'] == 0
    games = []
    required = ['--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss',
                '--resolve-throughout', '--idle-belief-budget']
    for spec in specs:
        games.append(raw_game(spec, *load_game(reader, base, spec)))
        folder = base/f"screen-{spec['seed']}-{spec['color']}"
        commands = []
        for i, role in enumerate(('candidate', 'parent')):
            commands.append([manifest['pythonPath'], str(ROOT/'benchmarks/misty_capacity_early/adapter.py'),
                '--early-king-guard', *(['--large-tree', '--source', str(ROOT/target['overlay'])] if i == 0 else []),
                '--local-portable', *required, '--seed', str(spec['seed']+1000000*i),
                '--stockfish', manifest['stockfish'], '--metrics', str(folder/(role+'.jsonl'))])
        assert reader.read(folder/'commands.json') == (commands if spec['color'] == 'white' else commands[::-1])
    points = sum(g['score'] for g in games)
    activated = sum(g['candidateLargeTrees'] for g in games)
    assert total['points'] == points and gate['candidateLargeTreeDecisions'] == activated
    assert gate['passed'] == (points >= target['minimumPoints'] and activated > 0)
    assert not any(gate[k] for k in ('linuxValidated', 'goalComplete', 'promotion', 'confirmation'))
    assert gate['sourcePins'] == len(target['hashes']) and gate['protocolSha256'] == identity['protocolSha256']
    return dict(passed=True, games=games, points=points, advanced=gate['passed'],
        candidateLargeTrees=activated, evidenceHost='macOS', linuxValidated=False,
        goalComplete=False, promotion=False, newGames=0, nativeSearch=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('contracts', 'review'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    reader = Reader()
    plan = reader.read(args.plan)
    target = reader.read(plan['targetProtocol'])
    base = ROOT/target['output']
    # Do not queue beside a live screen or create a misleading audit output.
    assert reader.read(base/'progress.json')['status'] == 'completed', 'Target screen remains live/incomplete'
    if args.stage:
        result = dict(passed=False, inputHashes=reader.hashes, newGames=0)
        try:
            result.update(contracts(reader, target, base) if args.stage == 'contracts'
                          else review(reader, plan, target, base))
            result['checkedAt'] = datetime.now(timezone.utc).isoformat()
        except BaseException as exc:
            result['error'] = repr(exc)
            raise
        finally:
            save(args.output/'result.json', result)
        print(json.dumps({k:v for k,v in result.items() if k not in ('inputHashes', 'games')}))
        return
    with locked_job(args.plan) as job:
        for stage in ('contracts', 'review'):
            folder = job.run(stage, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                '--stage', stage, '--output', job.out/stage], plan['processSeconds'])
            assert json.loads((folder/'result.json').read_text())['passed']
        save(job.out/'gate.json', dict(passed=True, newGames=0, nativeSearch=False,
            review='review/result.json', contracts='contracts/result.json',
            sourcePins=len(plan['hashes']), linuxValidated=False, goalComplete=False))


if __name__ == '__main__':
    main()
