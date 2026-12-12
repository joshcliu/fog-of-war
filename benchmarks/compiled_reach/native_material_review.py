"""Postgame material/reply analysis of an independently audited native cohort.

The three-pawn drop threshold selects descriptive examples, not a playing rule
or a strength gate. Referee positions are used only after decisions were made.
"""
import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation


def inspect(folder, spec, role):
    game = read(folder / 'summary.json')
    frames = read(folder / 'replay.json')['frames']
    rows = metrics(folder / (role + '.jsonl'))
    side = (spec['color'] == 'white') == (role == 'candidate')
    color = 'white' if side else 'black'
    score = game['score'] if role == 'candidate' else 1 - game['score']
    board = FowBoard()
    boards = []
    for frame in frames:
        if frame['ply']:
            board.push_uci(frame['move'])
        assert observation(board, side) == frame[color]
        boards.append(board.copy(stack=False))
    balances = [material(boards[r['ply']], side) for r in rows]
    drops = []
    for i, (row, following) in enumerate(zip(rows, rows[1:])):
        ply = row['ply']
        assert following['ply'] == ply + 2
        assert frames[ply + 1]['move'] == row['move']
        delta = balances[i + 1] - balances[i]
        if delta >= -3:
            continue
        reply = frames[ply + 2]['move']
        private = frames[ply][color]
        legal = {m.uci() for m in fow_moves(boards[ply])}
        represented = loses_material = truth = 0
        for fen in row['roots']:
            world = FowBoard(fen)
            assert world.turn == side and observation(world, side) == private
            assert {m.uci() for m in fow_moves(world)} == legal
            truth += world.board_fen() == boards[ply].board_fen()
            before = material(world, side)
            world.push_uci(row['move'])
            if reply in {m.uci() for m in fow_moves(world)}:
                represented += 1
                world.push_uci(reply)
                loses_material += material(world, side) < before
        drops.append(dict(ply=ply, move=row['move'], reply=reply, delta=delta,
                          materialBefore=balances[i], materialAfter=balances[i + 1],
                          source=row['source'], worlds=row['currentWorlds'],
                          roots=len(row['roots']), truthPlacementDraws=truth,
                          replyLegalDraws=represented, materialLossDraws=loses_material,
                          privateView=private, iterations=row['iterations'],
                          nodes=row['treeNodes'], policyAction=row.get('policyAction'),
                          guardRedirects=[g for g in row['guards']
                                          if g['completed'] and g['input'] != g['output']],
                          kingGuardChanged=(row.get('kingGuard') or {}).get('changed', False)))
    persistent = next((rows[i]['ply'] for i in range(len(rows) - 2)
                       if all(v <= -3 for v in balances[i:i + 3])), None)
    return dict(id=spec['id'], opponent=spec['opponent'], role=role, color=color,
                score=score, plies=game['plies'], decisions=len(rows),
                firstPersistentDeficitPly=persistent,
                finalMaterial=balances[-1] if balances else None,
                emptyDecisions=sum(r['currentWorlds'] == 0 for r in rows),
                materialDrops=drops)


def review(plan_path, audit_path):
    plan, audit = read(plan_path), read(audit_path)
    assert audit['passed'] and audit['complete'] and audit['normalGames'] == 48
    assert audit['study'] == plan['output']
    for name, digest in audit['pins'].items():
        assert sha(ROOT / name) == digest, name
    root = ROOT / plan['output']
    games = [inspect(root / spec['arm'] / spec['id'] / 'game', spec, role)
             for spec in plan['games'] if spec['stage'] == 'population'
             for role in ('candidate', 'opponent')]
    summary = {}
    for opponent in ('parent', 'frozen'):
        for role in ('candidate', 'opponent'):
            cell = [g for g in games if (g['opponent'], g['role']) == (opponent, role)]
            assert len(cell) == 24
            drops = [x for g in cell for x in g['materialDrops']]
            losses = [g for g in cell if g['score'] == 0]
            summary[opponent + '/' + role] = dict(
                games=len(cell), points=sum(g['score'] for g in cell),
                losses=len(losses), lossesWithAnyEmptyBelief=sum(g['emptyDecisions'] > 0 for g in losses),
                lossesDownAtLeastThree=sum(g['finalMaterial'] <= -3 for g in losses),
                drops=len(drops), dropSources=dict(Counter(x['source'] for x in drops)),
                dropsWithNoRoots=sum(x['roots'] == 0 for x in drops),
                dropsMissingReply=sum(x['roots'] > 0 and x['replyLegalDraws'] == 0 for x in drops),
                dropsRepresentingMaterialLoss=sum(x['materialLossDraws'] > 0 for x in drops))
    return dict(passed=True, summary=summary, games=games,
                pins={str(plan_path.relative_to(ROOT)): sha(plan_path),
                      str(audit_path.relative_to(ROOT)): sha(audit_path),
                      str(Path(__file__).relative_to(ROOT)): sha(Path(__file__))},
                limitations='Posthoc material changes are descriptive, not proof of mistakes. '
                'Represented replies can still have incorrect probabilities or values; missing '
                'search roots do not prove absence from the entire belief. No truth fed to actors.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with compute_slot('independent closed native-policy material/reply audit'):
        result = review(args.plan.resolve(), args.audit.resolve())
        save(args.output, result)
        print(result['summary'])
