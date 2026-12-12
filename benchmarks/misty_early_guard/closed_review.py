"""Read-only audit of sealed games; truth labels only after decisions exist."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def review(plan, item):
    import chess
    from referee import FowBoard, make_frame, fow_moves
    from benchmarks.misty_validation.audit import audit_game
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    folder = ROOT/item['folder']
    game = json.loads((folder/'summary.json').read_text())['games'][0]
    assert not game['failure'] and json.loads((folder/'audit.json').read_text())['passed']
    cohort = json.loads((ROOT/plan['cohortProtocol']).read_text())
    sides = [game['color'], 'white' if game['color']=='black' else 'black']
    specs = dict(zip(sides, [cohort['bots'][item['arm']], cohort['bots']['parent']]))
    stem = f"{game['seed']}-{game['color']}"
    rows = {s:[json.loads(v) for v in (folder/(stem+suffix)).read_text().splitlines()]
            for s,suffix in zip(sides, ['-metrics.jsonl', '-opponent-metrics.jsonl'])}
    replay = json.loads((folder/game['replay']).read_text())
    audit = audit_game(replay, rows, specs, cohort['screen'])
    candidate = rows[sides[0]]; side = sides[0]=='white'
    endings = {r['ply']:r for r in candidate[-3:]}
    labels = []
    board = FowBoard()
    for frame in replay['frames']:
        if frame['ply']: board.push_uci(frame['move'])
        assert make_frame(board, frame['clocks'], frame['move']) == frame
        row = endings.get(frame['ply'])
        if row is None: continue
        guard = row.get('kingGuard') or {}; counts = guard.get('counts', {})
        chosen = counts.get(row['move'])
        legal = list(fow_moves(board))
        actual = {m.uci(): risk(board, m.uci(), side) for m in legal}
        after = board.copy(stack=False); after.push_uci(row['move'])
        king = after.king(side)
        attackers = sorted(after.attackers(not side, king)) if king is not None else []
        visible = frame[sides[0]]
        # Official private wire order is python-chess square order, a1..h8.
        known = lambda sq: visible[sq] != '?'
        roots = row['roots']; actual_fen = board.fen(en_passant='xfen')
        labels.append(dict(ply=row['ply'], move=row['move'], source=row['source'],
            currentWorlds=row['currentWorlds'], complete=row['enumerationComplete'],
            guardReason=guard.get('reason'), selectedCounts=chosen,
            selectedEstimatedRisk=chosen[1]/chosen[0] if chosen and chosen[0] else None,
            zeroRiskActions=[m for m,c in counts.items() if c[0] and c[1]==0],
            guardChanged=guard.get('changed'), guardInput=guard.get('input'),
            selectedActualImmediateRisk=actual.get(row['move']),
            actualImmediateSafeActions=[m for m,r in actual.items() if r is False],
            actualRootFullFenInSearch=actual_fen in roots,
            actualRootPlacementInSearch=board.board_fen() in {FowBoard(f).board_fen() for f in roots},
            postMoveAttackers=[dict(square=chess.square_name(sq), piece=after.piece_at(sq).symbol(),
                locationVisibleBeforeMove=known(sq)) for sq in attackers],
            actualTruthUsedForDecision=False))
    return dict(passed=True, id=item['id'], arm=item['arm'], seed=game['seed'], color=game['color'],
        score=game['score'], result=game['result'], reason=game['reason'], plies=game['plies'],
        audit=audit, candidateEndingLabels=labels, partialCohort=True,
        limitations='Truth used only after sealed decisions for labels; safe immediate moves are not winning guarantees. '
            'Absence from32searchroots does not prove absence frommainbelief. Do not tune the live cohort or select on this subset.')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--case', type=int)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.case is not None:
        print(json.dumps(review(plan, plan['cases'][a.case]))); return
    with locked_job(a.plan) as job:
        reports = []
        for i,item in enumerate(plan['cases']):
            folder = job.run(item['id'], [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--case', i], 45)
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1]); assert result['passed']; reports.append(result)
        save(job.out/'audit.json', dict(passed=True, games=len(reports), reports=reports,
            cohortProtocolSha256=sha(ROOT/plan['cohortProtocol']), partialCohort=True,
            decisions=sum(sum(s['decisions'] for s in r['audit']['sides'].values()) for r in reports),
            newGames=0, selectionAuthorized=False, defaultChanged=False))


if __name__ == '__main__': main()
