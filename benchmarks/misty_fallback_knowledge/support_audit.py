"""Post-decision reconstruction of one sealed loss; never change a bot move."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def reconstruct(roots, own_move, observations, side, deadline):
    """Only logged belief roots, an own action and own observations enter here."""
    import chess
    from referee import FowBoard, fow_moves, observation
    worlds, paths = {}, []
    for fen in roots:
        assert time.monotonic() < deadline
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == observations[0]
        move = chess.Move.from_uci(own_move)
        assert move in fow_moves(board)
        board.push(move)
        if observation(board, side) != observations[1]:
            continue
        for reply in fow_moves(board):
            assert time.monotonic() < deadline
            after = board.copy(stack=False)
            after.push(reply)
            if observation(after, side) != observations[2]:
                continue
            # Native belief FENs use XFEN: retain only pseudo-legal EP, even
            # when orthodox check restrictions would make that EP illegal.
            endpoint = after.fen(en_passant='xfen')
            worlds[endpoint] = after
            paths.append(dict(parent=fen, reply=reply.uci(), endpoint=endpoint))
    return worlds, paths


def risk(board, uci, side):
    import chess
    from referee import fow_moves
    move = chess.Move.from_uci(uci)
    if move not in fow_moves(board):
        return None
    after = board.copy(stack=False)
    after.push(move)
    if after.king(not side) is None:
        return False
    return after.king(side) is None or after.is_attacked_by(not side, after.king(side))


def audit(plan, out):
    import chess
    from referee import FowBoard, observation
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    start = time.monotonic()
    wire, own = private_fixture(ROOT / plan['replay'], plan['color'])
    rows = {r['ply']: r for r in map(json.loads, (ROOT / plan['metrics']).read_text().splitlines())}
    first, last = plan['plies']
    old, new = rows[first], rows[last]
    assert last == first + 2 and old['enumerationComplete'] and new['enumerationComplete']
    assert len(old['roots']) == len(set(old['roots'])) == old['currentWorlds']
    assert old['move'] == own[first] and new['move'] == own[last]
    side = plan['color'] == 'white'
    worlds, paths = reconstruct(old['roots'], own[first], [wire[p] for p in range(first, last+1)],
                                side, start + plan['analysisSeconds'])
    counts = {move: [sum(r is not None for r in values), sum(r is True for r in values)]
              for move in new['kingGuard']['counts']
              for values in [[risk(b, move, side) for b in worlds.values()]]}
    checks = dict(cardinalityMatches=len(worlds) == new['currentWorlds'],
                  riskTableMatches=counts == new['kingGuard']['counts'],
                  allLoggedEndpointRootsReconstructed=set(new['roots']) <= set(worlds))
    sealed = dict(worlds=sorted(worlds), paths=paths, counts=counts, checks=checks,
                  suppliedPrivateObservations=[wire[p] for p in range(first, last+1)],
                  ownMove=own[first], strengthEvidence=False)
    save(out / 'private-reconstruction.json', sealed)

    # Referee truth is opened only after the reconstruction and risk table are sealed.
    replay = json.loads((ROOT / plan['replay']).read_text())
    actual = FowBoard()
    actual_roots = {}
    for frame in replay['frames'][:last+1]:
        if frame['ply']:
            actual.push_uci(frame['move'])
        if frame['ply'] in (first, last):
            assert observation(actual, side) == wire[frame['ply']]
            actual_roots[frame['ply']] = actual.fen(en_passant='xfen')
    table = {move: risk(actual, move, side) for move in counts}
    result = dict(passed=all(checks.values()), diagnosticOnly=True, strengthEvidence=False,
                  privateReconstructionSha256=sha(out / 'private-reconstruction.json'), checks=checks,
                  initialWorlds=len(old['roots']), reconstructedWorlds=len(worlds), paths=len(paths),
                  reportedWorlds=new['currentWorlds'], counts=counts,
                  reportedCounts=new['kingGuard']['counts'], chosen=new['move'],
                  actualInitialFullFenPresent=actual_roots[first] in old['roots'],
                  actualEndpointFullFenPresent=actual_roots[last] in worlds,
                  actualEndpointPlacementPresent=actual.board_fen() in {b.board_fen() for b in worlds.values()},
                  actualImmediateRisk=table, actualSafeActions=[m for m, v in table.items() if v is False],
                  actualFens=actual_roots, seconds=time.monotonic()-start,
                  note='Exact-table match validates this reconstruction only. No likelihood calibration, '
                       'new policy, sampled strength result, or claim an escape wins the game.')
    save(out / 'audit.json', result)
    print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--audit', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.audit:
        audit(plan, args.output)
        return
    with locked_job(args.plan) as job:
        folder = job.run('support', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                                    '--audit', '--output', job.out / 'support'], 60)
        save(job.out / 'gate.json', json.loads((folder / 'audit.json').read_text()))


if __name__ == '__main__':
    main()
