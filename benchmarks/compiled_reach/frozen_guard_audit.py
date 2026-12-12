"""Compare immediate outcomes for the frozen guard and a prespecified risk-only alternative."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read, sha


def private_alternative(row):
    guard = row['kingGuard']
    n, actual = guard['worlds'], row['move']
    assert guard['completed'] and n and guard['output'] == actual
    counts, values = guard['counts'], guard['values']
    if actual not in values or counts[actual][0] != n or not counts[actual][1]:
        return actual
    best = max(values.values())
    alternatives = [a for a, value in values.items() if counts[a][0] == n and best-value <= .2]
    if not alternatives:
        return actual
    pick = min(alternatives, key=lambda a: (counts[a][1], -values[a], a))
    return pick if counts[pick][1] < counts[actual][1] else actual


def main():
    directory = ROOT / 'results/sketch5-fast-material-games-2026-11-18-v1'
    plan = read(directory / 'protocol.json')
    total, bins, observations, inputs = Counter(), {}, [], {}
    for spec in plan['games']:
        if spec['stage'] != 'population' or spec['opponent'] != 'frozen':
            continue
        folder = directory / 'memory' / spec['id'] / 'game'
        assert read(folder/'audit.json')['passed'] and read(folder/'opponent.launch.json')['candidate'] == plan['labels']['release']
        for name in ('replay.json','opponent.jsonl'):
            inputs[str((folder/name).relative_to(ROOT))] = sha(folder/name)
        rows = [json.loads(line) for line in (folder/'opponent.jsonl').read_text().splitlines()]
        # Seal all choices before opening the referee replay.
        alternatives = {row['ply']:private_alternative(row) if (row.get('kingGuard') or {}).get('completed')
                        else row['move'] for row in rows}
        trace = {r['ply']:r for r in rows}
        frames = read(folder/'replay.json')['frames']
        board = FowBoard()
        seat = spec['color'] == 'black'
        side = 'white' if seat else 'black'
        total['games'] += 1
        for i,f in enumerate(frames[1:]):
            move = chess.Move.from_uci(f['move'])
            if board.turn == seat:
                row = trace[i]
                assert row['move'] == f['move'] and observation(board,seat) == frames[i][side]
                previous, alt = danger(board,move,seat), chess.Move.from_uci(alternatives[i])
                assert alt in fow_moves(board)
                new = danger(board,alt,seat)
                total['decisions'] += 1
                total['exposed'] += previous
                if row['iterations']:
                    total['searched'] += 1
                    total['publishedAboveExpansionCutoff'] += row['treeNodes'] + 256 > 8192
                guard = row.get('kingGuard') or {}
                if guard.get('completed'):
                    total['scans'] += 1
                    n, x = guard['counts'][row['move']]
                    if n:
                        fraction = x/n
                        band = 'zero' if x == 0 else '0-5%' if fraction <= .05 else '5-20%' if fraction <= .20 else 'above20%'
                        bucket = bins.setdefault(band,Counter())
                        bucket['moves'] += 1
                        bucket['observed'] += previous
                        bucket['sumForecast'] += fraction
                if alt != move:
                    total['different'] += 1
                    total['immediateRescues'] += previous and not new
                    total['immediateLossesIntroduced'] += new and not previous
                    observations.append(dict(game=spec['id'],ply=i,move=move.uci(),alternate=alt.uci(),
                        originalExposed=previous,alternateExposed=new))
            board.push(move)
    assert total['games'] == 24
    return dict(cohort=plan['id'],counts=total,bins=bins,changes=observations,inputs=inputs)


if __name__=='__main__':
    with compute_slot('frozen guard closed-game census'):
        result = main()
        with Path(sys.argv[1]).open('x') as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write('\n')
        print(result['counts'], result['bins'])
