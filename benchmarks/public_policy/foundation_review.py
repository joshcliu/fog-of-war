"""Independent post-export audit. Referee state never enters the actor encoder."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.public_policy.private_stream import FEATURES, export_actor
from benchmarks.public_policy.review import verify_game


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def audit_actor(replay, side, rows):
    """Rebuild expectations without calling Stream or its move generator."""
    board = FowBoard(); memory = ['?']*64; seen = [-1]*64; last = None
    index = 0; counts = Counter(); own = side == 'white'
    for ply, frame in enumerate(replay['frames'][:-1]):
        view = frame[side]
        for sq in range(64):
            if view[sq] != '?': memory[sq] = view[sq]; seen[sq] = ply
        action = replay['frames'][ply+1]['move']
        if board.turn == own:
            row = rows[index]; index += 1; feature = row['features']
            assert set(row) == {'features', 'target'} and set(feature) == FEATURES
            assert feature['side'] == side and feature['ply'] == ply
            assert feature['view'] == view
            assert feature['previousView'] == (replay['frames'][ply-1][side] if ply else None)
            assert feature['memory'] == ''.join(memory)
            assert feature['ages'] == [ply-t if t >= 0 else ply+1 for t in seen]
            assert feature['lastOwnMove'] == last
            assert feature['clock'] == frame['clocks'][int(not own)]
            assert feature['rights'] == board.clean_castling_rights() & (chess.BB_RANK_1 if own else chess.BB_RANK_8)
            legal = sorted(m.uci() for m in fow_moves(board))
            assert feature['legal'] == legal, (replay['id'], side, ply, set(legal)^set(feature['legal']))
            expected_ep = board.ep_square if any(board.generate_pseudo_legal_ep()) else None
            assert feature['ep'] == expected_ep, (replay['id'], side, ply, 'ep')
            assert row['target'] == action and action in legal
            move = chess.Move.from_uci(action)
            # Descriptive capture counts use the public-to-actor view only.
            capture = view[move.to_square] not in '?-' or (
                view[move.from_square].lower() == 'p' and move.from_square % 8 != move.to_square % 8)
            counts['decisions'] += 1; counts['captures'] += capture
            counts['legalActions'] += len(legal)
            counts['early' if ply < 24 else 'middle' if ply < 80 else 'late'] += 1
            counts['enPassant'] += board.is_en_passant(move)
            counts['castles'] += board.is_castling(move)
            counts['promotions'] += move.promotion is not None
            last = action
        board.push(chess.Move.from_uci(action))
    assert index == len(rows)
    return dict(counts)


def audit_game(replay, exports):
    rules = verify_game(replay)
    assert rules['termination'] == 'natural'
    return {side: audit_actor(replay, side, exports[side]) for side in ('white', 'black')}


def privacy_controls(replay, side, rows):
    mutated = deepcopy(replay); opponent = 'black' if side == 'white' else 'white'
    mutated['result'] = 'redacted'; mutated['reason'] = 'redacted'
    mutated['whitePlayerId'] = mutated['blackPlayerId'] = 'redacted'
    for ply, frame in enumerate(mutated['frames']):
        frame['board'] = '!'*64; frame[opponent] = '!'*64
        if ply and ((ply-1) % 2 == 0) != (side == 'white'):
            frame['move'] = 'not-an-action'
    assert canonical(export_actor(mutated, side)) == canonical(rows)
    for index in sorted({0, len(rows)//2, len(rows)-1}):
        prefix = export_actor(replay, side, stop_ply=rows[index]['features']['ply'])
        assert canonical(prefix) == canonical(rows[:index+1])
    rejected = []
    for name in ('memory', 'ages', 'rights', 'legal', 'target'):
        broken = deepcopy(rows)
        if name == 'memory': broken[0]['features']['memory'] = '!'*64
        elif name == 'ages': broken[0]['features']['ages'][0] += 1
        elif name == 'rights': broken[0]['features']['rights'] ^= chess.BB_A1
        elif name == 'legal': broken[0]['features']['legal'].append('a1a1')
        else: broken[0]['target'] = 'a1a1'
        try: audit_actor(replay, side, broken)
        except AssertionError: rejected.append(name)
        else: raise AssertionError('Negative control accepted: '+name)
    return dict(side=side, hiddenFieldInvariant=True, prefixes=min(3, len(rows)), rejected=rejected)


def synthetic_controls():
    from uniform_random import candidates
    cases = []
    for kind, fen in (
        ('blocked-pawn', '7k/8/8/8/8/4p3/4P3/7K w - - 0 1'),
        ('castle', 'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1'),
        ('promotion', '4k3/P7/8/8/8/8/8/4K3 w - - 0 1'),
        ('en-passant', '7k/3p4/8/4P3/8/8/8/7K b - - 0 1')):
        for mirror in (False, True):
            board = FowBoard(fen)
            if mirror: board = board.mirror()
            side = not board.turn if kind == 'en-passant' else board.turn
            previous = None
            if kind == 'en-passant':
                previous = observation(board, side)
                board.push(chess.Move.from_uci('d2d4' if mirror else 'd7d5'))
            view = observation(board, side)
            rights = board.clean_castling_rights() & (chess.BB_RANK_1 if side else chess.BB_RANK_8)
            private, moves = candidates(view, side, rights, previous)
            actual = sorted(m.uci() for m in moves)
            assert actual == sorted(m.uci() for m in fow_moves(board)), (kind, mirror)
            if kind == 'blocked-pawn':
                square = chess.E7 if mirror else chess.E2
                assert not any(m.from_square == square for m in moves)
            elif kind == 'castle': assert sum(board.is_castling(m) for m in moves) == 2
            elif kind == 'promotion': assert sum(m.promotion is not None for m in moves) == 4
            else: assert private.ep_square == board.ep_square and sum(board.is_en_passant(m) for m in moves) == 1
            cases.append(dict(kind=kind, side='white' if side else 'black', legal=actual))
    return dict(passed=True, fixtures=cases)
