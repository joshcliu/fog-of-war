"""Replay a private history and time both stages on an isolated package."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def probe(package, path, mode, out):
    sys.path[:0] = [str(package), str(package/'correctness/native'), str(package/'correctness/source/src'),
                    str(package/'runtime/site-packages'), str(package/'vendor/mit-starter'), str(ROOT)]
    import chess
    import thp_policy
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    thp_policy.configure(allow_unsupported=True)
    configure(package/'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    import fow_bounded as b
    import fow_rust
    from fow_chess import engine_v2
    for mod in (chess, thp_policy, fow_rust, b, engine_v2):
        assert Path(mod.__file__).resolve().is_relative_to(package), mod.__file__
    case = json.loads(path.read_text())
    assert set(case) == {'observations', 'ownMoves', 'side', 'seed', 'clock'}
    with startup_slot(out.parent/'slots', 1, out.with_suffix('.startup.jsonl'), out.stem):
        ctrl = Controller(case['side']=='white', case['seed'], catastrophe_shortcircuit=True)
    try:
        if mode=='off_fixed':
            b.ENABLE_EARLY_SOLVE = False
        if mode.endswith('_fixed'):
            b.refinement_iterations = lambda maximum: range(16)
            b.refinement_stop = lambda: False
        end = time.monotonic()+120
        for ply, view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                ctrl.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            ctrl.accept([view])
            ctrl.enum.advance(end)
            if not ctrl.enum.native.finished():
                return {'status':'reconstruction_deadline', 'ply':ply}
        legal = sorted(move.uci() for move in ctrl.history.legal_moves())
        times = {}
        complete = b.complete_decision
        def measure(solution, move, guard_start):
            result = complete(solution, move, guard_start)
            kept = getattr(b.CURRENT, 'fully_checked_decision', None)
            if kept is not None:
                key = 'early' if getattr(b.CURRENT, 'early_solve_only', False) else 'wide'
                times.setdefault(key, time.monotonic()-start)
            return result
        b.complete_decision = measure
        seed = b.seed_search_root
        wide_seeds = 0
        injections = 0
        def seed_root(*args):
            nonlocal wide_seeds, injections
            if not getattr(b.CURRENT, 'early_solve_only', False):
                if mode.endswith('_interrupt') and wide_seeds == 8:
                    injections += 1
                    raise b.BudgetExpired('injected incomplete wide initialization')
                wide_seeds += 1
            return seed(*args)
        b.seed_search_root = seed_root
        short = mode.endswith(('_short', '_interrupt'))
        start = time.monotonic()
        move, row = ctrl.play([], 30. if short else case['clock'], .5 if short else 2.)
        return dict(status='decided', mode=mode, caseHash=hashlib.sha256(path.read_bytes()).hexdigest(),
                    legal=legal, move=move.uci(), firstCheckedSeconds=times, injections=injections,
                    attemptedWideSeeds=wide_seeds, turn=row)
    finally:
        ctrl.close()


if __name__ == '__main__':
    package, case, mode, output = sys.argv[1:]
    out = Path(output)
    result = probe(Path(package).resolve(), Path(case), mode, out)
    with out.open('x') as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write('\n')
