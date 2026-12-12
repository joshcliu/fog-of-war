"""Registered exact-versus-sampled private-rollout architecture diagnostic."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
import multiprocessing
import os
from pathlib import Path
import random
import statistics
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read, save, sha
from research.private_rollouts import (Rules, World, PrivateInput, RolloutSearch,
    analytic_policy, exact_values, root_actions)
from research.history_particles import (FowBoard, fow_moves, observation, outcome,
    position_key, fen, Query, History)


def make_case(index, seed, library):
    """Synthetic known distributions, not reconstructed real-game beliefs.

    Selection checks only legality, nonterminal status and identical root inputs;
    never values, selected actions or outcomes of continuations.
    """
    rng = random.Random(seed)
    templates = [('a1', 'b1', 'a2', 'R'), ('e1', 'd1', 'e2', 'Q'),
                 ('g1', 'c1', 'g2', 'B'), ('c1', 'e3', 'c2', 'N')]
    king, piece, pawn, symbol = templates[(index // 2) % 4]
    side = index % 2 == 0
    base = FowBoard(None)
    base.turn = True
    for name, char in ((king, 'K'), (piece, symbol), (pawn, 'P')):
        base.set_piece_at(chess.parse_square(name), chess.Piece.from_symbol(char))
    visible = observation(base, True)
    hidden = [s for s, c in enumerate(visible) if c == '?']
    enemy = (chess.ROOK, chess.BISHOP, chess.QUEEN)[(index // 8) % 3]
    boards, seen = [], set()
    for _ in range(4096):
        squares = rng.sample(hidden, 3)
        if chess.square_rank(squares[2]) in (0, 7):
            continue
        b = base.copy(stack=False)
        for sq, kind in zip(squares, (chess.KING, enemy, chess.PAWN)):
            b.set_piece_at(sq, chess.Piece(kind, False))
        if not side:
            b = FowBoard(b.mirror().fen(en_passant='fen', promoted=True))
        expected = visible if side else ''.join(visible[square ^ 56].swapcase() for square in range(64))
        # A formerly empty pawn capture diagonal was hidden; placing an enemy
        # there reveals it. Test the resulting observation, not the empty-board mask.
        if observation(b, side) != expected:
            continue
        if outcome(b, Counter({position_key(b): 1})) is not None:
            continue
        text = fen(b)
        if text in seen:
            continue
        seen.add(text)
        boards.append(text)
        if len(boards) == 8:
            break
    assert len(boards) == 8
    rules = Rules(library)
    worlds = [World.fixture(b, rules) for b in boards]
    context = worlds[0].private[int(side)]
    assert all(w.private[int(side)] == context for w in worlds)
    actions = root_actions(worlds[0])
    assert len(actions) >= 2
    weights = list(range(1, 9))
    rng.shuffle(weights)
    weights = [x / 36 for x in weights]
    return dict(id=f'case-{index:02d}', side='white' if side else 'black',
                seed=seed, fens=boards, weights=weights, actions=actions,
                horizon=4 if (index // 2) % 2 else 6,
                private=asdict(context), synthetic=True, outcomeBlindSelection=True)


def reference_values(case):
    """Independent exhaustive recursion directly through the course referee.

    No native rules, transition cache, World.step or rollout estimator is used.
    The same declared private continuation policy is evaluated, not retrained.
    """
    side = case['side'] == 'white'
    def recurse(board, contexts, counts, remaining):
        result = outcome(board, counts)
        if result:
            value = 1. if result[0] == '1-0' else -1. if result[0] == '0-1' else 0.
            return value if side else -value
        if remaining == 0:
            return 0.
        total = 0.
        for action, mass in analytic_policy(contexts[int(board.turn)]):
            child, next_contexts, next_counts = step(board, contexts, counts, action)
            total += mass * recurse(child, next_contexts, next_counts, remaining - 1)
        return total
    def step(board, contexts, counts, action):
        move = chess.Move.from_uci(action)
        assert move in fow_moves(board)
        child = board.copy(stack=False)
        child.push(move)
        following = []
        for player in (False, True):
            old = contexts[int(player)]
            view = observation(child, player)
            # Derive known own rights independently from the exact transition.
            rights = int(child.clean_castling_rights()) & (
                chess.BB_RANK_1 if player else chess.BB_RANK_8)
            following.append(PrivateInput(player, view, old.view, rights,
                action if player == board.turn else old.last_own_move, old.ply + 1))
        next_counts = counts.copy()
        next_counts[position_key(child)] += 1
        return child, tuple(following), next_counts
    values = dict.fromkeys(case['actions'], 0.)
    for text, weight in zip(case['fens'], case['weights']):
        board = FowBoard(text)
        contexts = tuple(PrivateInput(p, observation(board, p), None,
            int(board.clean_castling_rights()) & (chess.BB_RANK_1 if p else chess.BB_RANK_8),
            None, 0) for p in (False, True))
        for action in case['actions']:
            child, following, counts = step(board, contexts, Counter({position_key(board): 1}), action)
            values[action] += weight * recurse(child, following, counts, case['horizon'] - 1)
    return values


def contracts(seed, library):
    native, python = Rules(library), Rules()
    fixtures = [
        ('opening', chess.STARTING_FEN, ['a2a3', 'b8c6', 'a3a4', 'c6b8']),
        ('castle-through-attack', '4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1', ['e1g1']),
        ('en-passant', '4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1', ['d7d5', 'e5d6']),
        ('promotion', '4k3/P7/8/8/8/8/8/4K3 w - - 0 1', ['a7a8n']),
        ('repetition', '7k/8/8/8/8/8/8/K7 w - - 0 1',
         ['a1b1', 'h8g8', 'b1a1', 'g8h8'] * 2),
        ('fifty-move', '7k/8/8/8/8/8/8/K7 w - - 99 45', ['a1b1'])]
    checked = []
    for name, initial, moves in fixtures:
        a, b = World.fixture(initial, native), World.fixture(initial, python)
        for action in moves:
            assert a == b
            a, b = a.step(action, native), b.step(action, python)
        assert a == b
        if name == 'repetition':
            assert a.terminal() == ('1/2-1/2', 'Threefold repetition')
        if name == 'fifty-move':
            assert a.terminal() == ('1/2-1/2', '50-move rule')
        checked.append(dict(name=name, moves=len(moves), terminal=a.terminal()))
    reveal = FowBoard('7k/8/8/8/4P3/8/8/K7 w - - 0 1')
    square = chess.D5
    assert observation(reveal, True)[square] == '?'
    reveal.set_piece_at(square, chess.Piece(chess.KNIGHT, False))
    assert observation(reveal, True)[square] == 'n'
    rng = random.Random(seed)
    a, b = World.fixture(chess.STARTING_FEN, native), World.fixture(chess.STARTING_FEN, python)
    for _ in range(160):
        assert a == b and a.terminal() == b.terminal()
        if a.terminal():
            a, b = World.fixture(chess.STARTING_FEN, native), World.fixture(chess.STARTING_FEN, python)
        action = rng.choice(a.private[int(a.snapshot.turn)].legal())
        a, b = a.step(action, native), b.step(action, python)
    case = make_case(0, seed + 1, library)
    worlds = [World.fixture(f, native) for f in case['fens']]
    context = worlds[0].private[1]
    assert len({w.private[0] for w in worlds}) > 1
    assert len({analytic_policy(w.private[1]) for w in worlds}) == 1
    try:
        analytic_policy(dict(**asdict(context), trueBoard=case['fens'][0]))
    except TypeError:
        pass
    else:
        raise AssertionError('Actor accepted hidden fields')
    full = RolloutSearch(worlds, case['weights'], case['actions'], 6, seed + 2, native)
    sliced = RolloutSearch(worlds, case['weights'], case['actions'], 6, seed + 2, native)
    assert sliced.advance(64, 0)['units'] == 0
    assert sliced.snapshot()['values'] is None
    full.advance(64, 60)
    slices = 0
    while sliced.rounds < 64:
        old = sliced.snapshot()
        sliced.advance(64, 60, 7)
        new = sliced.snapshot()
        assert new['rounds'] == sum(new['worldCounts'])
        if new['rounds'] == old['rounds']:
            assert new['sums'] == old['sums']
        slices += 1
        assert slices < 100000
    assert full.snapshot() == sliced.snapshot()
    # Same physical endpoint is not enough to merge private action memories.
    altered = PrivateInput(context.side, context.view, context.previous, context.rights, 'b1c1', context.ply)
    assert altered != context
    # Restore the existing sampled-history interface from a public initial board.
    state = World.fixture(chess.STARTING_FEN, native)
    whites, blacks = [state.private[1].view], [state.private[0].view]
    moves = ['a2a3', 'b8c6', 'a3a4', 'c6b8']
    for action in moves:
        state = state.step(action, native)
        whites.append(state.private[1].view)
        blacks.append(state.private[0].view)
    query = Query.from_private(dict(side='white', observations=whites,
        ownMoves={'1': 'a2a3', '3': 'a3a4'}, liveEndpoint=True))
    history = History(state.snapshot.fen, tuple(moves), tuple(whites), tuple(blacks), state.repetitions)
    assert World.from_history(query, history, native) == state
    return dict(passed=True, fixtures=checked, randomTransitions=160, pawnCaptureVisibilityRegression=True,
                hiddenWorldInvariance=True, hiddenFieldsRejected=True,
                balancedCommitChecks=slices, interruptedEqualsUninterrupted=True,
                sampledHistoryInterface=True, zeroDeadlineNoWork=True)


def initialize(queue):
    os.sched_setaffinity(0, {queue.get()})


def run_case(job):
    out = ROOT / job['output']
    out.mkdir(exist_ok=False)
    library = ROOT / job['library']
    case = make_case(job['index'], job['caseSeed'], library)
    save(out / 'case.json', case)
    rules = Rules(library)
    worlds = [World.fixture(f, rules) for f in case['fens']]
    began = time.monotonic()
    exact = exact_values(worlds, case['weights'], case['actions'], case['horizon'], rules)
    exact_seconds = time.monotonic() - began
    reference = reference_values(case)
    assert max(abs(exact[a] - reference[a]) for a in exact) < 1e-12
    clairvoyant = exact_values(worlds, case['weights'], case['actions'], case['horizon'], rules, True)
    save(out / 'oracle.json', dict(private=exact, independentReference=reference,
        clairvoyantControl=clairvoyant, exactSeconds=exact_seconds,
        controlMeaning='Physical-state maximizing/minimizing control, also changes the continuation policy; not a pure information-only ablation.'))
    runs = []
    for seed in job['sampleSeeds']:
        rules = Rules(library)
        sample_worlds = [World.fixture(f, rules) for f in case['fens']]
        search = RolloutSearch(sample_worlds, case['weights'], case['actions'], case['horizon'], seed, rules)
        started = time.monotonic()
        for budget in (32, 128, 512):
            chunk = search.advance(budget, 120.)
            if search.rounds != budget:
                raise TimeoutError('Fixed-work diagnostic exceeded 120 seconds')
            record = search.snapshot()
            error = [record['values'][a] - exact[a] for a in case['actions']]
            runs.append(dict(seed=seed, budget=budget, seconds=time.monotonic() - started,
                snapshot=record, squaredError=statistics.mean(x*x for x in error),
                exactRegret=max(exact.values())-exact[record['chosen']],
                rulesCalls=rules.calls, cacheHits=rules.hits, chunkSeconds=chunk['seconds']))
    summary = dict(id=case['id'], side=case['side'], horizon=case['horizon'], actions=len(exact),
        nonflat=max(exact.values())-min(exact.values()) >= .1,
        clairvoyantDifference=max(abs(exact[a]-clairvoyant[a]) for a in exact),
        exactSeconds=exact_seconds, nativeReferenceParity=True, cpu=list(os.sched_getaffinity(0)), runs=runs)
    save(out / 'summary.json', summary)
    return summary


def summarize(rows):
    metrics = {}
    for budget in (32, 128, 512):
        runs = [r for row in rows for r in row['runs'] if r['budget'] == budget]
        latencies = sorted(r['seconds'] for r in runs)
        metrics[str(budget)] = dict(rmse=math.sqrt(statistics.mean(r['squaredError'] for r in runs)),
            meanExactRegret=statistics.mean(r['exactRegret'] for r in runs),
            worstExactRegret=max(r['exactRegret'] for r in runs),
            p95Seconds=latencies[math.ceil(.95*len(latencies))-1],
            samples=len(runs), totalTransitions=sum(r['snapshot']['steps'] for r in runs))
    checks = dict(nonflatAtLeastEight=sum(r['nonflat'] for r in rows) >= 8,
        clairvoyantControlDifferent=any(r['clairvoyantDifference'] > .01 for r in rows),
        rmse512AtMostPoint08=metrics['512']['rmse'] <= .08,
        rmseReduction20Percent=metrics['512']['rmse'] <= .8*metrics['32']['rmse'],
        meanExactRegretAtMostPoint04=metrics['512']['meanExactRegret'] <= .04,
        worstExactRegretAtMostPoint25=metrics['512']['worstExactRegret'] <= .25,
        p95For128AtMostOneSecond=metrics['128']['p95Seconds'] <= 1.,
        p95For512AtMostFourSeconds=metrics['512']['p95Seconds'] <= 4.)
    return dict(metrics=metrics, checks=checks, diagnosticGate=all(checks.values()),
                cases=len(rows), syntheticOnly=True, playingGames=0, strengthQualified=False,
                nonflatCases=sum(r['nonflat'] for r in rows),
                permittedNext='Separately registered authentic-history/private-rollout diagnostic; no automatic games.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    began = time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins = {p: sha(ROOT / p) for p in plan['hashes']}
            assert pins == plan['hashes']
            save(out / 'inputs-before.json', pins)
            os.sched_setaffinity(0, {plan['cpus'][0]})
            save(out / 'runtime.json', dict(python=sys.version, host=os.uname().nodename,
                cpus=plan['cpus'], workers=plan['workers'], gpu=False, load=os.getloadavg(),
                startedAt=datetime.now(timezone.utc).isoformat()))
            save(out / 'contracts.json', contracts(plan['contractSeed'], ROOT / plan['library']))
            (out / 'cases').mkdir()
            context = multiprocessing.get_context('spawn')
            queue = context.Queue()
            for cpu in plan['cpus']:
                queue.put(cpu)
            rows = []
            with ProcessPoolExecutor(max_workers=plan['workers'], mp_context=context, initializer=initialize, initargs=(queue,)) as pool:
                futures = [pool.submit(run_case, job) for job in plan['jobs']]
                for future in as_completed(futures):
                    rows.append(future.result())
                    temporary = out / 'progress.tmp'
                    temporary.write_text(json.dumps(dict(completed=len(rows), total=len(futures))))
                    temporary.replace(out / 'progress.json')
            rows.sort(key=lambda r: r['id'])
            save(out / 'results.json', rows)
            save(out / 'gate.json', summarize(rows))
            after = {p: sha(ROOT / p) for p in plan['hashes']}
            save(out / 'inputs-after.json', after)
            assert after == pins
            save(out / 'terminal.json', dict(completed=True, provenancePassed=True,
                seconds=time.monotonic()-began, finishedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:
        save(out / 'failure.json', dict(error=repr(error), traceback=traceback.format_exc(), seconds=time.monotonic()-began))
        raise


if __name__ == '__main__':
    main()
