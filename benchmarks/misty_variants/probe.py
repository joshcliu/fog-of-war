"""Fixed-work Misty root-breadth diagnostic. Input contains private history only."""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_bridge.adapter import PrivateHistory, decode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--stockfish', required=True)
    p.add_argument('--roots', type=int, choices=[32, 256], required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    case = json.loads(args.case.read_text())
    if set(case) != {'perspective', 'events', 'id'}:
        raise ValueError('Unexpected input: only private history is permitted')
    for key in list(os.environ):
        if key.startswith(('FOW_', 'PYTHON_ENGINE_')):
            del os.environ[key]
    os.environ.update(FOW_REQUIRE_RUST='1', FOW_STOCKFISH=args.stockfish,
                      RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1',
                      PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',
                      PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')
    from fow_chess.engine_profile import PROFILES
    from fow_chess.selfplay import PerspectiveView
    import chess
    strategy = replace(PROFILES['v1.6'], i_sample_size=args.roots).build_strategy(
        seed=args.seed, time_budget_seconds=None, p_max_size=16_000_000,
        iterations=128, capture_telemetry=True)
    # Fixed-work diagnostics deliberately disable clock-based search allocation.
    strategy._clock_time_enabled = False
    side = case['perspective'] == 'white'
    history = PrivateHistory(side)
    start = time.monotonic()
    strategy.reset(side)
    try:
        for event in case['events']:
            if set(event) - {'kind', 'observation', 'ownMove'}:
                raise ValueError('Unexpected private event field')
            obs = history.accept(event['observation'])
            if event['kind'] == 'initial':
                continue
            if event['kind'] == 'own':
                strategy.observe_own_move(chess.Move.from_uci(event['ownMove']), obs)
            elif event['kind'] == 'opponent':
                strategy.observe_opp_move(obs)
            else:
                raise ValueError('Unknown private event')
        history_seconds = time.monotonic() - start
        visible, pieces = decode(history.current)
        legal = history.legal_moves()
        view = PerspectiveView(side, legal, visible, pieces, 180000, 2000)
        start = time.monotonic()
        move = strategy.pick_move(view)
        elapsed = time.monotonic() - start
        solution = strategy._engine.last_solution
        if solution is None:
            raise ValueError('Policy bypass: this case cannot measure search breadth')
        row = dict(case=case['id'], seed=args.seed, requestedRoots=args.roots,
                   actualRoots=solution.n_roots, iterations=solution.iterations,
                   treeNodes=solution.total_tree_nodes, move=move.uci(),
                   legal=move in legal, searchSeconds=elapsed,
                   historySeconds=history_seconds, beliefSize=strategy._engine.enumerator.size,
                   policy={m.uci(): v for m, v in solution.strategy_at_root.items()}, value=solution.value_at_root,
                   diagnosticsOnly=True)
        if not row['legal'] or row['iterations'] != 128:
            raise ValueError('Fixed-work or legality gate failed: ' + str(row))
        if row['actualRoots'] != min(args.roots, row['beliefSize']):
            raise ValueError('Root-count gate failed')
        with args.output.open('x') as f:
            json.dump(row, f, indent=2)
    finally:
        strategy.close()


if __name__ == '__main__':
    main()
