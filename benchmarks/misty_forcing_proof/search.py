"""Default-off offline move finder; all candidates share one clock/node budget."""
import time

import chess
from referee import FowBoard
from benchmarks.misty_forcing_proof.proof import certify_move


def find_attack(original, legal_moves, context, *, enabled=False, seconds=.25, max_nodes=50000):
    start = time.monotonic()
    report = dict(original=original, move=original, changed=False, status='disabled',
                  nodes=0, attempts=[], certificate=None, seconds=0.)
    if not enabled:
        return report
    legal = sorted(set(legal_moves))
    if original not in legal:
        raise ValueError('Original move is outside private legal actions')
    deadline = start+seconds
    if not context['roots']:
        report.update(status='ineligible', seconds=time.monotonic()-start)
        return report
    first = FowBoard(context['roots'][0])
    report['status'] = 'no_proof'
    for uci in legal:
        if time.monotonic() >= deadline or report['nodes'] >= max_nodes:
            report['status'] = 'incomplete'
            break
        move = chess.Move.from_uci(uci)
        if not (first.piece_type_at(move.from_square) == chess.PAWN or first.is_capture(move)):
            continue
        proof = certify_move(**context, move=uci, deadline=deadline,
                             max_nodes=max_nodes-report['nodes'])
        report['nodes'] += proof['nodes']
        report['attempts'].append(dict(move=uci, status=proof['status'], nodes=proof['nodes']))
        if proof['certified']:
            report.update(status='proved', move=uci, changed=uci != original, certificate=proof)
            break
        if proof['status'] == 'incomplete':
            report['status'] = 'incomplete'
            break
    report['seconds'] = time.monotonic()-start
    return report
