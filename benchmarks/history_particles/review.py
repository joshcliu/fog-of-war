"""Independent, from-public-start audit of exported hidden histories."""
from collections import Counter
import hashlib
import math
from pathlib import Path
import sys

import chess
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard, observation, fow_moves, position_key, outcome


def audit(private, export, public_fixture_fen=chess.STARTING_FEN):
    side = private['side'] == 'white'
    expected = private['observations']
    own = private['ownMoves']
    assert export['targetPly'] == len(expected) - 1
    if export['state'] != 'complete':
        assert not export['histories'], 'Incomplete histories must not be published'
        return dict(histories=0, distinctHistories=0, distinctEndpoints=0, passed=True)
    assert export['completedPlies'] == len(expected) - 1
    assert export['histories']
    mass = 0.
    paths, endpoints = set(), set()
    for record in export['histories']:
        board = FowBoard(public_fixture_fen)
        initial_turn = board.turn
        views = {True: [observation(board, True)], False: [observation(board, False)]}
        moves = {True: {}, False: {}}
        counts = Counter([position_key(board)])
        target_log = 0.
        assert len(record['actions']) == len(expected) - 1
        assert observation(board, side) == expected[0]
        for ply, action in enumerate(record['actions'], 1):
            assert outcome(board, counts) is None, 'Trajectory continued after termination'
            legal = fow_moves(board)
            move = chess.Move.from_uci(action)
            assert move in legal
            if board.turn == side:
                assert own[str(ply)] == action
            else:
                target_log -= math.log(len(legal))
            moves[board.turn][str(ply)] = action
            board.push(move)
            counts[position_key(board)] += 1
            for color in (True, False):
                views[color].append(observation(board, color))
            assert views[side][-1] == expected[ply], f'Observation mismatch at {ply}'
        if private['liveEndpoint']:
            assert outcome(board, counts) is None
        assert board.fen(en_passant='fen', promoted=True) == record['fen']
        assert abs(target_log - record['logTarget']) < 1e-10
        assert math.isfinite(record['logProposal']) and record['logProposal'] <= 0
        for color, name in ((True, 'white'), (False, 'black')):
            assert record[name] == dict(side=name, observations=views[color], ownMoves=moves[color])
        identity = hashlib.sha256((' '.join(record['actions'])).encode()).hexdigest()
        assert identity == record['pathId']
        assert math.isfinite(record['weight']) and record['weight'] > 0
        mass += record['weight']
        paths.add(tuple(record['actions']))
        endpoints.add(record['fen'])
    assert abs(mass - 1) < 1e-9
    return dict(histories=len(export['histories']), distinctHistories=len(paths),
                distinctEndpoints=len(endpoints), passed=True)


def truth_audit(private, export, replay):
    """Descriptive coverage AFTER outputs are sealed; never an actor input."""
    target = len(private['observations']) - 1
    frames = replay['frames'][:target + 1]
    assert len(frames) == target + 1
    board = FowBoard()
    for ply, frame in enumerate(frames):
        assert frame['ply'] == ply
        if ply:
            action = frame['move']
            if str(ply) in private['ownMoves']:
                assert private['ownMoves'][str(ply)] == action
            board.push(board.parse_uci(action))
        assert frame[private['side']] == private['observations'][ply]
    actual_fen = board.fen(en_passant='fen', promoted=True)
    placement = board.board_fen()
    return dict(actualEndpointPresent=any(h['fen'] == actual_fen for h in export['histories']),
                actualPlacementPresent=any(FowBoard(h['fen']).board_fen() == placement for h in export['histories']),
                truthUsedAfterSealing=True)

