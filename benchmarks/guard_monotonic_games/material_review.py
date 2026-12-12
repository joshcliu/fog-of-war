"""Passive descriptions of material deterioration; never a policy or gate.

The post-hoc deficit threshold is three pawn units for three own observations;
individual two-ply drops must exceed three units. These choose examples for
review, not a preregistered strength metric. Full boards are
read only after all audited decisions have been made.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from referee import FowBoard, fow_moves, observation
from benchmarks.public_prior_games.gameplay_review import material


def read(path):
    return json.loads(path.read_text())


def inspect(folder):
    assert read(folder / 'audit.json')['passed']
    summary = read(folder / 'summary.json')
    side = summary['white']
    frames = read(folder / 'replay.json')['frames']
    board = FowBoard()
    boards = []
    for frame in frames:
        if frame['ply']:
            board.push_uci(frame['move'])
        assert frame['white' if side else 'black'] == observation(board, side)
        boards.append(board.copy())
    rows = [json.loads(line) for line in
            (folder / 'candidate-metrics.jsonl').read_text().splitlines()]
    balances = [material(boards[row['ply']], side) for row in rows]
    persistent = next((i for i in range(len(rows) - 2)
                       if all(v <= -3 for v in balances[i:i + 3])), None)
    swings = []
    for i in range(len(rows) - 1):
        row, following = rows[i:i + 2]
        ply = row['ply']
        assert following['ply'] == ply + 2
        assert frames[ply + 1]['move'] == row['move']
        delta = balances[i + 1] - balances[i]
        if delta >= -3:
            continue
        reply = frames[ply + 2]['move']
        # Ask whether the eventual reply was legal in each saved search root.
        # This does not use that reply to change, select or evaluate a move.
        legal_reply = captures_reply = 0
        for fen in row['roots']:
            root = FowBoard(fen)
            before = material(root, side)
            root.push_uci(row['move'])
            replies = {move.uci(): move for move in fow_moves(root)}
            if reply in replies:
                legal_reply += 1
                root.push(replies[reply])
                captures_reply += material(root, side) < before
        swings.append(dict(
            ply=ply, move=row['move'], reply=reply, delta=delta,
            materialBefore=balances[i], materialNext=balances[i + 1],
            privateView=observation(boards[ply], side),
            source=row['source'], worlds=row['currentWorlds'],
            enumerationComplete=row['enumerationComplete'],
            coverage=row['snapshot']['coverage'] if row['snapshot'] else None,
            searchRoots=len(row['roots']), actualReplyLegalInRoots=legal_reply,
            actualReplyLosesMaterialInRoots=captures_reply,
            decisionSeconds=row['decisionSeconds'],
            iterations=row['iterations'], guards=row['guards']))
    return dict(id=summary['id'], score=summary['score'],
                firstPersistentDeficitPly=rows[persistent]['ply'] if persistent is not None else None,
                ownDecisionMaterial=balances, materialDrops=swings)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--study', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not read(args.study / 'terminal.json')['failed']
    games = [inspect(path) for path in sorted(args.study.glob('screen-*/game'))]
    assert len(games) == 24
    result = dict(games=games, truthOnlyPostDecision=True,
                  descriptiveThresholdOnly=True, strengthSelectionMetric=False,
                  causalClaim=False, sampleCountsAreNotProbabilities=True)
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    for game in games:
        if game['score'] == 0:
            print(json.dumps({k: game[k] for k in
                  ('id', 'firstPersistentDeficitPly', 'materialDrops')}))


if __name__ == '__main__':
    main()
