"""Opt-in emergency-only royal-capture/certain-loss filter, using private facts.

Uncertified does not mean safe. No hidden-square filling, learned scores, belief
samples, opponent moves or referee state enter this policy.
"""
import time

import chess
from research.selfplay.private_tactics import certify


def choose(view, side, legal, original, source, *, enabled=False, end=0., now=time.monotonic):
    report = dict(enabled=enabled, source=source, original=original, selected=original,
                  changed=False, completed=True, reason='disabled', certificates=[])
    if not enabled or source != 'emergency':
        if enabled:
            report['reason'] = 'preserve non-emergency decision'
        return original, report
    if original not in legal or len(set(legal)) != len(legal):
        raise ValueError('Invalid private legal actions')

    class Expired(Exception):
        pass

    def check():
        if now() >= end:
            raise Expired

    try:
        check()
        # A royal capture ends the game before any opponent reply. Preserve it
        # even if the moving player's king is also attacked on the resulting board.
        enemy_king = 'k' if side else 'K'
        for action in sorted(legal):
            check()
            if view[chess.Move.from_uci(action).to_square] == enemy_king:
                report.update(selected=action, changed=action != original,
                              reason='immediate royal capture')
                return action, report
        cert = certify(view, side, original, legal)
        report['certificates'].append(dict(move=original, attackers=cert.attackers))
        if not cert.certified_loss:
            report['reason'] = 'no certain loss; preserve original'
            return original, report
        for action in sorted(legal):
            check()
            if action == original:
                continue
            cert = certify(view, side, action, legal)
            report['certificates'].append(dict(move=action, attackers=cert.attackers))
            if not cert.certified_loss:
                check()
                report.update(selected=action, changed=True,
                              reason='first legal move without certain loss')
                return action, report
        check()
        report['reason'] = 'all actions certainly lose; preserve original'
        return original, report
    except Expired:
        report.update(completed=False, changed=False, selected=original,
                      reason='deadline; preserve original')
        return original, report
