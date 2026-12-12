"""Independent conservation audit of already saved draws; no new sampling."""
import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.learning_data import read, save, sha


def captures_before(replay, side):
    """Independent reconstruction without the model/InventoryStream classes."""
    captured = []
    records = {}
    own = side == 'white'
    for ply, frame in enumerate(replay['frames'][:-1]):
        if (ply % 2 == 0) != own:
            continue
        records[ply] = list(captured)
        move = chess.Move.from_uci(replay['frames'][ply+1]['move'])
        view = frame[side]
        target, actor = view[move.to_square], view[move.from_square]
        assert actor in ('PNBRQK' if own else 'pnbrqk')
        if target in ('pnbrqk' if own else 'PNBRQK'):
            piece = target.lower()
        elif actor.lower() == 'p' and move.from_square % 8 != move.to_square % 8:
            assert target == '-'
            piece = 'p'
        else:
            continue
        color = (move.to_square % 8 + move.to_square // 8) % 2
        captured.append((piece, color))
    return records


def possible(tokens, captures, side, ply):
    counts = Counter()
    def record(piece, color):
        counts[(piece, color) if piece == 'b' else piece] += 1
    for square, token in enumerate(tokens):
        if token:
            actual = square if side == 'white' else square ^ 56
            record('pnbrqk'[int(token)-1], (actual % 8 + actual // 8) % 2)
    for piece, color in captures:
        record(piece, color)
    # All original non-pawns must exist either alive or among our captures.
    # Each excess non-pawn consumes one of the eight initial pawn identities.
    native = {'n': 2, ('b', 0): 1, ('b', 1): 1, 'r': 2, 'q': 1}
    moves = ply // 2 if side == 'white' else (ply + 1) // 2
    return (sum(counts.values()) == 16 and counts['k'] == 1 and counts['p'] <= 8
            and all(counts[k] >= v for k, v in native.items())
            and 5 * (8-counts['p']) <= moves)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    out = ROOT / plan['output']; out.mkdir(exist_ok=False)
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            source = read(ROOT / plan['diagnosticPlan'])
            folder = ROOT / source['output']
            evidence = read(folder / 'review.json')
            ledgers = {}; true_positions = 0
            for entry in source['games']:
                replay = read(ROOT / entry['path'])
                for side in ('white', 'black'):
                    ledger = captures_before(replay, side)
                    expected = read(folder / f'{entry["id"]}-{side}-facts.json')
                    for ply, captures in ledger.items():
                        assert [list(x) for x in captures] == expected[str(ply)]['captures']
                        enemy = 'pnbrqk' if side == 'white' else 'PNBRQK'
                        tokens = [0]*64
                        for sq, char in enumerate(replay['frames'][ply]['board']):
                            if char in enemy:
                                tokens[sq if side == 'white' else sq^56] = enemy.index(char)+1
                        assert possible(tokens, captures, side, ply)
                        true_positions += 1
                    ledgers[entry['id'], side] = ledger
            reports = {}
            for name in source['models']:
                rows = read(folder / (name+'-contexts.json'))
                audited = 0; invalid = 0; empties = 0
                with np.load(folder / (name+'-draws.npz'), allow_pickle=False) as arrays:
                    assert len(arrays.files) == len(rows)
                    for row in rows:
                        identifier = f'{row["game"]}-{row["side"]}-{row["ply"]}'
                        draws = arrays[identifier]
                        assert draws.shape == (64, 64)
                        captures = ledgers[row['game'], row['side']][row['ply']]
                        failed = sum(not possible(tokens, captures, row['side'], row['ply']) for tokens in draws)
                        assert failed == row['invalid'], identifier
                        invalid += failed; audited += len(draws); empties += failed == len(draws)
                assert invalid == evidence['summaries'][name]['invalid']
                reports[name] = dict(audited=audited, invalid=invalid, contextsWithoutAnyValidSample=empties)
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            save(out / 'review.json', dict(passed=True, independentPrivateCaptureReconstruction=True,
                independentOriginalUnitConservation=True, actualPlacements=true_positions,
                reports=reports, newSamples=False, newTraining=False, strengthEvidence=False))
    except BaseException as exc:
        save(out / 'failure.json', dict(error=repr(exc)))
        raise


if __name__ == '__main__':
    main()
