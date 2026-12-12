"""Measure terminal points earned by White's prepared reply to a natural block."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
import time
from types import SimpleNamespace

from benchmarks.v6_live_forks import family as live
from benchmarks.v7_opening_best_response import queen_continuation as parent

base = parent.base
prefix = parent.prefix
ID = 'local-v7-queen-block-games-2026-11-27-v1'
PLAN = base.PLANS / (ID + '.json')
OUT = base.ROOT / 'results' / ID


def register():
    config = json.loads(parent.PLAN.read_bytes())
    files = [parent.PLAN, Path(__file__).resolve(), base.ROOT / 'benchmarks/overflow_fork/family.py',
             base.ROOT / 'benchmarks/v5_deadline_reserve/player.py']
    pins = config['pins'] | {str(f.relative_to(base.ROOT)): base.digest(f) for f in files}
    base.write(PLAN, dict(id=ID, parent=parent.ID, pins=pins,
        seeds=[3551100001 + 2048*i for i in range(32)], orderSeed=3551400101, bootstrap=3551500101,
        design='Conditional Mac terminal screen for a White continuation. Register before the parent assessment. Both White arms play the same certified 1.c3 and 2.Qa4 from the standard initial position with the same normal-clock frozen v7 Black. The only policy difference is a frozen third move after one or both observable blocks. Pair by seed, randomize the two arms between two match lanes. All 32 fresh pairs count, including early wins and unrecognized defenses. No forced moves from Black or repeated starts. Charge real elapsed time at 180+2, rounds=0. Save both seats’ complete postgame traces. Matching seeds do not guarantee identical histories. Report also pairs that reached the same eligible block, without using subgroup results for selection.',
        gate='Only a passing proxy assessment with a verified frozen player earns games. Require at least eight actual third-move substitutions, a net gain of at least 3 White points in 32 matched pairs, a positive seed-paired 95% lower bootstrap bound, zero forfeits and audited private actions and clocks. Stop on error or forfeit, preserve partials. A pass earns a fresh color-balanced comparison against ordinary v7. This White-only screen cannot establish overall specialist strength.'))


def play(config, seed, arm, player, table, eligible):
    dest = OUT / f'{seed}-{arm}'
    dest.mkdir()
    game = live.Game()
    with ExitStack() as scope:
        seats = []
        for idx, side in enumerate('wb'):
            args = SimpleNamespace(brain=str(base.ROOT/config['brain']), engine=str(base.ROOT/config['engine']),
                                   seed=seed + 1000000*idx, rounds=0, role='candidate', laboratory=False,
                                   opening_side=side)
            seat = live.Seat(player if idx == 0 else live.CONTROL, args, side)
            seats.append(seat)
            scope.callback(seat.close)
        outcome = live.play(game, seats)
    live.log_game(dest, 'game', game, outcome)
    if outcome['failedSide']:
        raise RuntimeError(f'{dest.name}: {outcome}')

    board = base.referee.FowBoard()
    repetitions = Counter([base.referee.position_key(board)])
    private_key = hashlib.sha256(b'v7-opening-v1/white').digest()
    third = None
    sources = Counter()
    assert len(game.trace) + 1 == len(game.frames)
    for ply, row in enumerate(game.trace):
        mover = ply % 2
        assert row['side'] == base.SIDES[mover] and base.referee.outcome(board, repetitions) is None
        before, after = (f['clocks'] for f in game.frames[ply:ply+2])
        assert abs(row['bank'] - before[mover]) < 2e-5 and 0 < after[mover] <= before[mover]+2.001
        assert before[1-mover] == after[1-mover]
        action = board.parse_uci(row['move'])
        assert action in base.referee.fow_moves(board)
        sources[row['decisionSource']] += 1
        expected = None
        if ply in (0, 2, 4):
            previous = game.frames[ply-1]['move'] if ply else '-'
            views = [f['white'] for f in game.frames[max(0, ply-1):ply+1]]
            private_key = prefix.key(private_key, previous, views)
            expected = table['white'].get(private_key.hex())
            if ply < 4:
                assert expected == ('c2c3' if ply == 0 else 'd1a4')
            if ply == 4:
                third = dict(key=private_key.hex(), eligible=private_key.hex() in eligible,
                             native=row.get('openingNative', row['move']), played=row['move'])
            if ply < 4 or arm == 'prepared':
                assert private_key.hex() == row['openingKey']
        assert bool(row.get('certifiedOpening')) == (expected is not None)
        if expected is not None:
            assert row['move'] == expected
        elif row['decisionSource'] == 'search':
            assert row['move'] == row['choice']
        board.push(action)
        repetitions[base.referee.position_key(board)] += 1
        assert game.frames[ply+1] == base.referee.make_frame(board, after, row['move'])
    assert base.referee.outcome(board, repetitions) == (outcome['result'], outcome['reason'])
    receipt = dict(seed=seed, arm=arm, points={'1-0':1, '1/2-1/2':.5, '0-1':0}[outcome['result']],
                   third=third, sources=sources, outcome=outcome, plies=len(game.trace),
                   replay=base.digest(dest/'game.json.gz'))
    base.write(dest/'receipt.json', receipt)
    return receipt


def run():
    plan = json.loads(PLAN.read_bytes())
    assert all(base.digest(base.ROOT/k) == v for k, v in plan['pins'].items())
    gate = parent.OUT/'result.json'
    result = json.loads(gate.read_bytes())
    OUT.mkdir(exist_ok=False)
    if not result['qualifies']:
        base.write(OUT/'decision.json', dict(games=0, parent=base.digest(gate), reason='parent gate failed'))
        return
    try:
        config = json.loads(parent.PLAN.read_bytes())
        opening = json.loads((prefix.PARENT/'policy.json').read_bytes())
        prepared = json.loads((parent.OUT/'policy.json').read_bytes())
        frozen = json.loads((parent.OUT/'frozen.json').read_bytes())
        assert prepared == {'white': opening['white'] | result['selected'], 'black': {}}
        assert frozen['policy'] == base.digest(parent.OUT/'policy.json')
        assert frozen['player'] == base.digest(parent.OUT/'player.py') and frozen['protocol'] == base.digest(parent.PLAN)
        source = (parent.OUT/'player.py').read_text()
        assert source == prefix.replace(prefix.player_source(prepared), 'and seq<=2 and not prefix',
                                        'and seq<=3 and not prefix')
        native = prefix.player_source(opening)
        base.write(OUT/'admission.json', dict(parent=base.digest(gate), prepared=frozen,
                   ordinaryContinuation=hashlib.sha256(native.encode()).hexdigest(), protocol=base.digest(PLAN)))
        arms = {'opening': (prefix.make_controller(native), opening),
                'prepared': (prefix.make_controller(source), prepared)}
        os.environ.update(prefix.scorer_env(base.ROOT, sys.executable), FOW_PRIOR_MODEL=str(base.ROOT/config['model']),
                          OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
        pairs = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for seed in plan['seeds']:
                order = list(arms)
                random.Random(plan['orderSeed'] + seed).shuffle(order)
                jobs = {a: pool.submit(play, config, seed, a, *arms[a], set(result['selected'])) for a in order}
                pair = {a: job.result() for a, job in jobs.items()}
                pairs.append(pair)
                base.write(OUT/f'pair-{seed}.json', pair)
        diffs = [r['prepared']['points'] - r['opening']['points'] for r in pairs]
        rng = random.Random(plan['bootstrap'])
        boot = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(10000))
        changes = sum(1 for r in pairs if (t := r['prepared']['third']) and t['native'] != t['played'])
        matched = [r for r in pairs if all(t['third'] and t['third']['eligible'] for t in r.values())
                   and r['prepared']['third']['key'] == r['opening']['third']['key']]
        summary = {}
        for arm in arms:
            points = [r[arm]['points'] for r in pairs]
            summary[arm] = dict(points=sum(points), wdl=[points.count(x) for x in (1, .5, 0)],
                                commonBlockPoints=sum(r[arm]['points'] for r in matched))
        base.write(OUT/'result.json', dict(arms=summary, games=2*len(pairs), changed=changes,
                   commonBlockPairs=len(matched), pairedGain=mean(diffs), paired95=[boot[249],boot[9749]],
                   forfeits=0, qualifies=changes >= 8 and sum(diffs) >= 3 and boot[249] > 0))
    except BaseException as exc:
        base.write(OUT/'failure.json', dict(error=repr(exc)))
        raise


if __name__ == '__main__':
    if sys.argv[1:] == ['register']:
        register()
    elif sys.argv[1:] in ([], ['wait']):
        if sys.argv[1:]:
            while not (parent.OUT/'result.json').exists():
                if (parent.OUT/'failure.json').exists():
                    raise SystemExit('parent stopped for review')
                time.sleep(15)
        with base.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register, wait or no arguments')
