"""Additional emergency selection using a certified retained location only."""
import time
import chess
from benchmarks.misty_bridge.adapter import decode, infer_ep
from benchmarks.misty_hidden_captor.policy import choose as parent_choose, check, Expired


def choose(history, legal, ledger, recent=(), *, enabled=False, end, now=time.monotonic):
    selected, parent = parent_choose(history, legal, recent, enabled=True, end=end, now=now)
    report = dict(enabled=enabled, completed=False, applied=False, fact=None,
                  before=selected.uci(), after=selected.uci(), reason='disabled', risks=[])
    output = dict(parent, locationMemory=report)
    if not enabled: return selected, output
    if parent['reason'] == 'visible royal capture':
        report.update(completed=True, reason='royal priority'); return selected, output
    if not parent['completed'] or not parent['shieldGuard']['completed'] or not parent['hiddenCaptor']['completed']:
        report['reason'] = 'incomplete parent'; return selected, output
    if history.ply <= 0 or (history.ply % 2 == 0) != history.side:
        report.update(completed=True, reason='not after opponent turn'); return selected, output
    try:
        check(end, now)
        assert ledger.ply == history.ply and ledger.current == history.current
        fact = ledger.snapshot()
        if fact is not None and (fact['sourcePly'] == history.ply or history.current[fact['square']] != '?'):
            report.update(completed=True, reason='fresh or visible fact already handled by parent'); return selected, output
        if fact is None:
            report.update(completed=True, reason='no certified retained location'); return selected, output
        report['fact'] = fact
        _, pieces = decode(history.current)
        board = chess.Board(None); board.set_piece_map(pieces); board.turn = history.side
        board.castling_rights = history.rights
        board.ep_square = infer_ep(history.previous, history.current, history.side)
        # Legal actions remain those delivered by current private visibility.
        assert all(m.to_square != fact['square'] for m in legal)
        risks = {}
        for move in sorted(legal, key=lambda m: m.uci()):
            attacked_by = []
            for kind in fact['types']:
                check(end, now)
                projected = board.copy(stack=False)
                projected.set_piece_at(fact['square'], chess.Piece(kind, not history.side))
                projected.push(move)
                king = projected.king(history.side)
                if king is None or king in projected.attacks(fact['square']): attacked_by.append(kind)
            risks[move.uci()] = bool(attacked_by)
            report['risks'].append(dict(move=move.uci(), possibleCaptorTypesAttackingKing=attacked_by))
        check(end, now)
        report.update(completed=True, reason='selected move outside possible captor attacks')
        if not risks[selected.uci()]: return selected, output
        scores = {r['move']: tuple(r['rank']) for r in parent['scores']}
        visible_rank = scores[selected.uci()][:2]
        alternatives = [m for m in sorted(legal, key=lambda m: m.uci())
                        if not risks[m.uci()] and scores[m.uci()][:2] >= visible_rank]
        if not alternatives:
            report['reason'] = 'no no-worse-visible-safety alternative'; return selected, output
        best = max(alternatives, key=lambda m: scores[m.uci()])
        report.update(applied=True, after=best.uci(), reason='avoid possible attack from retained certified location')
        return best, output
    except Expired:
        report.update(completed=False, reason='deadline; retained completed parent move')
        return selected, output
