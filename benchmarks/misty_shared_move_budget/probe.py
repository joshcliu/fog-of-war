"""Necessary replay bound: different pieces share the opponent's move budget.

Each required visible piece takes its cheapest relaxed ancestor independently.
Reusing an ancestor and ignoring blockers only weaken the lower bound. A castle
can move two pieces with one action, so reserve one extra piece move whenever
the ancestor still has opponent castling rights. No probabilities or pruning
of merely unlikely histories are introduced.
"""
from collections import deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
import time

import chess
from referee import FowBoard, fow_moves, observation

HORIZON = 4


def neighbors(state, white):
    role, square = divmod(state, 64)
    x, y = square % 8, square // 8
    out = {state}
    def add(r, a, b):
        if 0 <= a < 8 and 0 <= b < 8:
            out.add(r*64+b*8+a)
    if role == 0:
        dy = 1 if white else -1
        for dx in (-1, 0, 1):
            if y+dy == (7 if white else 0):
                for r in range(1, 5): add(r, x+dx, y+dy)
            else: add(0, x+dx, y+dy)
        if y == (1 if white else 6): add(0, x, y+2*dy)
    elif role == 1:
        for dx, dy in ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
            add(role, x+dx, y+dy)
    elif role == 5:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1): add(role, x+dx, y+dy)
        add(role, x+2, y); add(role, x-2, y)
    else:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            if role == 2 and (dx == 0 or dy == 0): continue
            if role == 3 and dx != 0 and dy != 0: continue
            for n in range(1, 8): add(role, x+dx*n, y+dy*n)
    return out


@lru_cache(maxsize=2)
def reversed_graph(white):
    reverse = [[] for _ in range(384)]
    for origin in range(384):
        for target in neighbors(origin, white): reverse[target].append(origin)
    return reverse


@lru_cache(maxsize=768)
def distances(white, target):
    result = [HORIZON+1]*384
    result[target] = 0
    queue = deque([target]); reverse = reversed_graph(white)
    while queue:
        current = queue.popleft()
        if result[current] == HORIZON: continue
        for predecessor in reverse[current]:
            if result[predecessor] > result[current]+1:
                result[predecessor] = result[current]+1
                queue.append(predecessor)
    return tuple(result)


def assess(board, tracker, future_view, opponent_moves):
    assert 0 <= opponent_moves <= HORIZON and len(future_view) == 64
    enemy = not tracker
    origins = [(piece.piece_type-1)*64+square for square, piece in board.piece_map().items() if piece.color == enemy]
    targets = [(chess.Piece.from_symbol(c).piece_type-1)*64+i for i, c in enumerate(future_view)
               if c not in '?-' and c.isupper() == enemy]
    costs = [min((distances(enemy, target)[origin] for origin in origins), default=HORIZON+1) for target in targets]
    individual = all(cost <= opponent_moves for cost in costs)
    # Rights are structural, not ordinary-chess check legality. The referee's
    # Fog castling can ignore check, but cannot create rights after they are lost.
    castle_credit = int(opponent_moves > 0 and bool(board.castling_rights & board.occupied_co[enemy]))
    lower = sum(costs)
    return dict(individual=individual, shared=individual and lower <= opponent_moves+castle_credit,
                lowerBoundPieceMoves=lower, actionBudget=opponent_moves,
                castleCredit=castle_credit, targetCosts=costs)


def full_view(board):
    return ''.join(board.piece_at(i).symbol() if board.piece_at(i) else '-' for i in range(64))


def feasible(board, side, events, enabled):
    used = 0
    for event in events:
        used += int(not event['own'])
        if used > HORIZON: break
        verdict = assess(board, side, event['view'], used)
        if not verdict['shared' if enabled else 'individual']: return False
    return True


def contracts(plan):
    rng = random.Random(plan['seed'])
    fixtures = [chess.STARTING_FEN, 'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '1k6/P7/8/8/8/8/7p/7K w - - 0 1',
        '7k/8/2n5/8/8/2N5/8/K7 w - - 0 1',
        '7k/8/6p1/8/8/1P6/8/K7 w - - 0 1']
    transitions = 0; windows = 0; special = {'castles': 0, 'promotions': 0, 'enPassant': 0}
    for fen in fixtures:
        for mirror in (False, True):
            initial = FowBoard(fen)
            if mirror: initial = FowBoard(initial.mirror().fen(en_passant='fen'))
            for move in fow_moves(initial):
                after = initial.copy(stack=False); after.push(move)
                verdict = assess(initial, not initial.turn, full_view(after), 1)
                assert verdict['shared'], (initial.fen(), move.uci(), verdict)
                transitions += 1
                special['castles'] += int(initial.is_castling(move))
                special['promotions'] += int(bool(move.promotion))
                special['enPassant'] += int(initial.is_en_passant(move))
            for _ in range(plan['trajectoriesPerStart']):
                boards = [initial.copy(stack=False)]; movers = []
                for _ in range(8):
                    board = boards[-1]
                    choices = [m for m in fow_moves(board) if board.piece_type_at(m.to_square) != chess.KING]
                    if not choices: break
                    nxt = board.copy(stack=False); movers.append(board.turn); nxt.push(rng.choice(choices)); boards.append(nxt)
                for i in range(len(boards)-1):
                    for j in range(i+1, len(boards)):
                        for side in (False, True):
                            count = sum(mover != side for mover in movers[i:j])
                            if count > HORIZON: continue
                            assert assess(boards[i], side, observation(boards[j], side), count)['shared']
                            assert assess(boards[i], side, full_view(boards[j]), count)['shared']
                            windows += 1
    assert all(special.values())
    # Individually feasible: either knight could move once. Jointly impossible:
    # both required destinations cannot be occupied after a single black move.
    board = FowBoard('1n2k1n1/8/8/8/8/8/8/4K3 b - - 0 1')
    view = ['?']*64; view[chess.A6] = view[chess.H6] = 'n'
    demo = assess(board, True, ''.join(view), 1)
    assert demo['individual'] and not demo['shared'] and demo['lowerBoundPieceMoves'] == 2
    # Exhaustive oracle enumeration supplies only observations and own moves.
    exact = []
    for i in range(plan['exactCases']):
        start = FowBoard(fixtures[4+i%2]); side = bool(i%2); real = start.copy(stack=False); events = []
        for _ in range(4):
            choices = [m for m in fow_moves(real) if real.piece_type_at(m.to_square) != chess.KING]
            move = rng.choice(choices); own = real.turn == side; real.push(move)
            events.append(dict(own=own, move=move.uci() if own else None, view=observation(real, side)))
        def enumerate_all(enabled):
            visits = 0
            def walk(board, depth):
                nonlocal visits
                visits += 1
                assert visits <= plan['maximumExactVisits']
                if depth == len(events): return {board.fen(en_passant='fen')}
                if enabled and not feasible(board, side, events[depth:], True): return set()
                event = events[depth]; results = set(); choices = list(fow_moves(board))
                if event['own']: choices = [m for m in choices if m.uci() == event['move']]
                for move in choices:
                    nxt = board.copy(stack=False); nxt.push(move)
                    if observation(nxt, side) == event['view']: results.update(walk(nxt, depth+1))
                return results
            return walk(start, 0), visits
        oracle, off_visits = enumerate_all(False); candidate, on_visits = enumerate_all(True)
        assert oracle and oracle == candidate
        exact.append(dict(case=i, worlds=len(oracle), oracleVisits=off_visits, filteredVisits=on_visits,
                          supportSha256=hashlib.sha256('\n'.join(sorted(oracle)).encode()).hexdigest()))
    return dict(passed=True, officialTransitions=transitions, validTrajectoryWindows=windows,
                special=special, distinctPieceDemo=demo, exactSetCases=exact)


def private(plan, cases):
    records = []; start = time.monotonic()
    for case in cases:
        side = case['side'] == 'white'; roots = []
        for fen in case['roots']:
            board = FowBoard(fen)
            assert observation(board, side) == case['view']
            independent = feasible(board, side, case['events'], False)
            shared = feasible(board, side, case['events'], True)
            assert not shared or independent
            roots.append(dict(fen=fen, individual=independent, shared=shared))
        records.append(dict(id=case['id'], game=case['game'], roots=len(roots),
            individualSurvivors=sum(r['individual'] for r in roots),
            sharedSurvivors=sum(r['shared'] for r in roots), rows=roots))
    survivors = sum(r['individualSurvivors'] for r in records)
    extra = sum(r['individualSurvivors']-r['sharedSurvivors'] for r in records)
    games = sorted({r['game'] for r in records if r['individualSurvivors'] > r['sharedSurvivors']})
    passed = (sum(r['roots'] for r in records) >= plan['minimumRootQueries'] and survivors > 0
        and extra/survivors >= plan['minimumAdditionalFraction'] and len(games) >= plan['minimumImprovedGames'])
    return dict(passed=True, useful=passed, cases=records, seconds=time.monotonic()-start,
        rootQueries=sum(r['roots'] for r in records), individualSurvivors=survivors,
        additionalRejections=extra, additionalFraction=extra/survivors if survivors else None,
        improvedGames=games, newGames=0, engineCalls=0, privateInputsOnly=True,
        limitation='Saved root sample diagnostic, not entire replay frontier or runtime/recovery/strength improvement.')
