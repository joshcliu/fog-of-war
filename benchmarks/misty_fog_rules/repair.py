"""Fog-compatible search serialization and narrowly scoped solver containment.

Installed by maintained Misty launchers. Historical source trees and packages
are immutable; their old scores continue to identify the uncorrected versions.
"""
import re


def fog_root_fen(self, board):
    # Standard legal EP excludes pinned pawns. Fog chess ignores check, so
    # pseudo-legal EP must survive the Python -> Rust search boundary.
    return board.fen(en_passant='xfen')


def install_rules():
    from fow_chess.rules import ChessRules
    ChessRules.root_fen = fog_root_fen


def discard_invalid_search(engine, error):
    """Reject the known consistency failure; all unrelated errors still escape.

    Never publish a checkpoint from the invalid tree or carry that tree into the
    next turn. The private-history ledger and its validated belief are retained.
    Caller must return an already validated action from the current observation.
    """
    if type(error) is not ValueError or not re.fullmatch(
            r'inconsistent owner/actions in information set [0-9]+', str(error)):
        raise error
    for name in ('_eq_engine', '_prev_root_ids', '_prev_played_action_key',
                 'last_solution', 'last_root_fens'):
        setattr(engine, name, None)
