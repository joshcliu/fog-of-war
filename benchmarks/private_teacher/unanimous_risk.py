"""Shadow a full-retained-pool veto on every training-family teacher turn."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from referee import FowBoard, observation
from benchmarks.belief_value.data import read, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets


def alternative(row, legal):
    guard = row.get('kingGuard') or {}
    counts = guard.get('counts', {})
    values = guard.get('values', {})
    n = row['currentWorlds']
    move = row['move']
    if (not n or not guard.get('completed') or n != guard.get('worlds') or
            not row['enumerationComplete'] or guard.get('output') != move or
            (guard.get('endpoint'), guard.get('digest')) != (row['endpoint'], row['digest'])):
        return None
    if set(counts) != set(legal) or any(total != n or not 0 <= exposed <= n for total, exposed in counts.values()):
        return None
    if counts[move][1] != n:
        return None
    candidates = [a for a in legal if counts[a][1] == 0 and a in values and math.isfinite(values[a])]
    return min(candidates, key=lambda a: (-values[a], a), default=None)


def run(collection):
    plan = read(collection / 'protocol.json')
    specs = [s for s in plan['games'] if s['split'] == 'train']
    assert len(specs) == 384
    cases = []
    turns = 0
    for spec in specs:
        folder = collection / f"game-{spec['index']:04d}"
        result = read(folder / 'result.json')
        assert result['spec'] == spec and result['audit']['passed']
        for side in ('white', 'black'):
            if spec['opponent'] != 'selfplay' and (side == 'white') != spec['teacherWhite']:
                continue
            path = folder / side / 'private-rpc.jsonl'
            sealed = []
            with path.open() as trace:
                for line in trace:
                    message = json.loads(line)
                    reply = message['value']
                    if message['direction'] != 'output' or 'row' not in reply:
                        continue
                    turns += 1
                    row = reply['row']
                    assert row['move'] == reply['move'] and row['ply'] == reply['ply']
                    replacement = alternative(row, reply['legal'])
                    if replacement:
                        sealed.append((row, reply['legal'], reply['observation'], replacement))
            if not sealed:
                continue
            # Referee data enter only after the proposals for this stream are fixed.
            ref = read(folder / 'referee.json')
            for row, legal, view, replacement in sealed:
                ply = row['ply']
                board = FowBoard(ref['frames'][ply]['fen'])
                assert ref['moves'][ply] == row['move'] and observation(board, side == 'white') == view
                actual = dict(zip(legal, king_danger_targets(board, legal)))
                cases.append(dict(game=spec['index'], side=side, ply=ply,
                                  fullRetainedWorlds=row['currentWorlds'], move=row['move'], alternative=replacement,
                                  lossBefore=bool(actual[row['move']]), lossAfter=bool(actual[replacement]),
                                  commitStages=row['commits'], finalGuardReason=row['kingGuard']['reason']))
    outcomes = Counter(f"{int(c['lossBefore'])}->{int(c['lossAfter'])}" for c in cases)
    return dict(games=len(specs), teacherTurns=turns, interventions=len(cases),
                immediateKingLossOutcomes=outcomes, cases=cases, scriptSha256=sha(Path(__file__)),
                diagnostic='Training-family descriptive census. Actual hidden positions label the two one-ply '
                'actions after proposals are sealed. Subsequent play was not simulated.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('collection', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with compute_slot('complete-pool-veto-opportunity'):
        result = run(args.collection)
        with args.output.open('x') as handle:
            json.dump(result, handle, indent=2)
            handle.write('\n')
        print(json.dumps({k: v for k, v in result.items() if k != 'cases'}))
