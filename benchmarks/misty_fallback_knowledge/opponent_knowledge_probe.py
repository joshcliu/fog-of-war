"""Development-only opponent-information probe; no production policy or search."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save


def hidden_king(previous, current, observer):
    """A sufficient one-enemy-turn deduction, conservatively excluding castling."""
    import chess
    from benchmarks.misty_bridge.adapter import decode
    old, new = decode(previous)[1], decode(current)[1]
    king = chess.Piece(chess.KING, not observer)
    origins = [s for s, p in old.items() if p == king]
    if len(origins) != 1 or king in new.values():
        return None
    origin = origins[0]
    if current[origin] != '-' or origin in (chess.E1, chess.E8):
        return None
    vanished = {s for s, p in old.items() if p.color == observer and new.get(s) != p}
    if len(vanished) > 1:
        return None
    candidates = []
    for target in chess.SquareSet(chess.BB_KING_ATTACKS[origin]):
        if current[target] != '?':
            continue
        if old.get(target) and old[target].color != observer:
            continue
        if vanished and target not in vanished:
            continue
        if not vanished and old.get(target) and old[target].color == observer:
            continue
        candidates.append(target)
    return candidates[0] if len(candidates) == 1 else None


def model(previous, current, observer):
    """Only hypothetical opponent observations enter; unknown blockers stay uncertain."""
    import chess
    from referee import FowBoard
    from benchmarks.misty_bridge.adapter import PrivateHistory, decode
    history = PrivateHistory(observer)
    history.accept(previous)
    history.accept(current)
    legal = sorted(history.legal_moves(), key=lambda m: m.uci())
    target = hidden_king(previous, current, observer)
    potential_threats = []
    if target is not None:
        board = FowBoard(None)
        board.set_piece_map(decode(current)[1])
        board.turn = observer
        board.set_piece_at(target, chess.Piece(chess.KING, not observer))
        for move in legal:
            after = board.copy(stack=False)
            after.push(move)
            if after.is_attacked_by(observer, target):
                potential_threats.append(move.uci())
    # This is a fixed toy behavioral model, not a fitted/calibrated posterior.
    q = {m.uci(): (0.5 / len(legal) +
                  (0.5 / len(potential_threats) if m.uci() in potential_threats else 0.0))
         if potential_threats else 1.0 / len(legal) for m in legal}
    assert abs(sum(q.values()) - 1.0) < 1e-12
    return q, target, potential_threats


def checks(seed, trials):
    import chess
    from referee import FowBoard, fow_moves, observation
    rng = random.Random(seed)
    transitions = inferences = 0
    for _ in range(trials):
        board = FowBoard(None)
        squares = rng.sample(range(64), 12)
        board.set_piece_at(squares[0], chess.Piece(chess.KING, chess.WHITE))
        board.set_piece_at(squares[1], chess.Piece(chess.KING, chess.BLACK))
        for sq in squares[2:]:
            board.set_piece_at(sq, chess.Piece(rng.choice([chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN]), rng.choice([True, False])))
        board.turn = rng.choice([True, False])
        observer = not board.turn
        previous = observation(board, observer)
        for move in fow_moves(board):
            after = board.copy(stack=False)
            after.push(move)
            target = hidden_king(previous, observation(after, observer), observer)
            transitions += 1
            if target is not None:
                inferences += 1
                assert target == after.king(not observer), (board.fen(), move.uci(), target)
    assert inferences > 0
    return dict(transitions=transitions, exactInferences=inferences, falseInferences=0)


def probe(plan, out):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    started = time.monotonic()
    regressions = checks(plan['seed'], plan['trials'])
    sealed = json.loads((ROOT / plan['privateReconstruction']).read_text())
    parents = sorted({p['parent'] for p in sealed['paths']})
    distributions, descriptions = {}, []
    for fen in parents:
        board = FowBoard(fen)
        observer = not board.turn
        previous = observation(board, observer)
        board.push_uci(sealed['ownMove'])
        q, target, threats = model(previous, observation(board, observer), observer)
        assert set(q) == {m.uci() for m in fow_moves(board)}, 'Private legal set mismatch'
        distributions[fen] = q
        descriptions.append(dict(parent=fen, target=chess.square_name(target) if target is not None else None,
                                 possibleThreats=threats, legalCount=len(q)))
    weights = {name: defaultdict(float) for name in ('uniform_transitions', 'private_threat_mixture')}
    for path in sealed['paths']:
        q = distributions[path['parent']]
        weights['uniform_transitions'][path['endpoint']] += 1.0 / len(parents) / len(q)
        weights['private_threat_mixture'][path['endpoint']] += q[path['reply']] / len(parents)
    weights['uniform_states'] = {fen: 1.0 / len(sealed['worlds']) for fen in sealed['worlds']}
    tables = {}
    for name, mass in weights.items():
        assert set(mass) == set(sealed['worlds']) and all(v > 0 for v in mass.values())
        z = sum(mass.values())
        mass = {fen: value/z for fen, value in mass.items()}
        tables[name] = {move: sum(value * risk(FowBoard(fen), move, False) for fen, value in mass.items())
                        for move in sealed['counts']}
    result = dict(passed=True, diagnosticOnly=True, developmentOnly=True, strengthEvidence=False,
                  regressions=regressions, parentStates=len(parents), endpointStates=len(sealed['worlds']),
                  descriptions=descriptions, exposureMass=tables,
                  seconds=time.monotonic()-started,
                  note='Selected known loss; no new decisions or held-out validation. Risk mass is conditional '
                       'on a toy50/50 model and uniform parent prior, not a calibrated probability. '
                       'Threat rays through fog are possible, not certified. Current Resolve weights are '
                       'not replaced; this probes only history-conditioned modeled exposure.')
    assert result['seconds'] < plan['analysisSeconds']
    save(out / 'probe.json', result)
    print(json.dumps(dict(passed=True, regressions=regressions, exposureMass=tables)), flush=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--probe', action='store_true'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.probe:
        probe(plan, a.output)
        return
    with locked_job(a.plan) as job:
        folder = job.run('probe', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                                 '--probe', '--output', job.out / 'probe'], 90)
        save(job.out / 'gate.json', json.loads((folder / 'probe.json').read_text()))


if __name__ == '__main__': main()
