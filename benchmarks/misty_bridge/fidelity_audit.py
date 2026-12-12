"""Diagnostic-only audit of pinned Misty artifacts, configuration and private replay.

Run on Sketch5 through remote_compute.py (which owns both locks). No games,
candidate changes, memory-limit changes or strength claims are made here.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / 'benchmarks/plans/sketch5-misty-fidelity-audit-2026-10-29.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2)
        f.write('\n')


def check_hashes(mapping):
    for name, expected in mapping.items():
        assert sha(ROOT / name) == expected, name
    return len(mapping)


def probe(args, manifest):
    # Identical clean environment to the frozen MIT adapter, before imports.
    for key in list(os.environ):
        if key.startswith(('FOW_', 'PYTHON_ENGINE_')):
            del os.environ[key]
    os.environ.update(FOW_REQUIRE_RUST='1', FOW_STOCKFISH=manifest['stockfish'],
        RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1',
        PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',
        PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')
    sys.path[:0] = [str(ROOT), str(Path(manifest['source']) / 'scripts')]
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory, decode
    from fow_chess.engine_profile import PROFILES
    from fow_chess.engine_protocol import EngineObservation, VisiblePiece
    from fow_chess.protocol_adapter import move_to_protocol
    from fow_chess.selfplay import PerspectiveView
    from fow_chess.rust_health import require
    require(strict=True)
    import live_move_worker as worker
    case = json.loads((ROOT / args.case).read_text())
    assert set(case) == {'perspective', 'events', 'id'}
    side = case['perspective'] == 'white'
    if args.mode == 'direct':
        strategy = PROFILES['v1.6'].build_strategy(seed=args.seed,
            time_budget_seconds=5., p_max_size=16_000_000, capture_telemetry=True)
    else:
        runtime = worker._StrategyRuntime({'id': 'python-v2-v1.6'}, args.seed, manifest['stockfish'])
        strategy = runtime.enter()
    config = {k: v for k, v in vars(strategy).items()
              if k.startswith('_') and isinstance(v, (str, int, float, bool, type(None)))
              and k not in {'_capture_telemetry'}}
    flags = {k: v for k, v in os.environ.items() if k.startswith(('FOW_', 'PYTHON_ENGINE_'))}
    # Equal fixed work isolates input/strategy parity from host scheduling.
    # These overrides are diagnostic only, recorded, and never used for games.
    strategy._iterations = 128
    strategy._clock_time_enabled = False
    strategy.set_time_budget(None)
    strategy.reset(side)  # Both use the same seed; game-id salting is audited separately.
    history = PrivateHistory(side)
    states = []
    try:
        for event in case['events']:
            assert not set(event) - {'kind', 'observation', 'ownMove'}
            obs = history.accept(event['observation'])
            if event['kind'] == 'initial':
                continue
            own = event['kind'] == 'own'
            move = chess.Move.from_uci(event['ownMove']) if own else None
            if args.mode == 'direct':
                if own:
                    strategy.observe_own_move(move, obs)
                else:
                    strategy.observe_opp_move(obs)
            else:
                wire = EngineObservation(ply=history.ply, kind='own_move' if own else 'opp_move',
                    visibility_mask=int(obs.visibility_mask),
                    visible_pieces=tuple((sq, VisiblePiece(p.symbol().upper(), 'white' if p.color else 'black'))
                                         for sq, p in sorted(obs.visible_pieces.items())),
                    own_capture_square=obs.own_capture_square,
                    opp_capture_landing_square=obs.opp_capture_landing_square,
                    own_move=move_to_protocol(move) if own else None)
                req = SimpleNamespace(observation_transcript=(wire,))
                # Exercise the real production feed, without its watchdog veto.
                worker._feed_transcript_budgeted(strategy, req, 0, None, time.monotonic())
            pool = strategy._engine.enumerator
            assert pool.size <= 500_000, 'Bounded audit snapshot limit'
            digest = hashlib.sha256('\n'.join(sorted(pool.positions)).encode()).hexdigest()
            states.append(dict(ply=history.ply, size=pool.size, sha256=digest))
        visible, pieces = decode(history.current)
        legal = history.legal_moves()
        move = strategy.pick_move(PerspectiveView(side, legal, visible, pieces, 180000, 2000))
        sol = strategy._engine.last_solution
        assert sol is not None and sol.iterations == 128
        assert move in legal
        save(args.output, dict(case=case['id'], mode=args.mode, seed=args.seed,
            config=config, flags=flags, states=states,
            observationHistory=strategy._observation_history_events,
            move=move.uci(), iterations=sol.iterations, roots=sol.n_roots,
            nodes=sol.total_tree_nodes, value=sol.value_at_root,
            policy={m.uci(): v for m, v in sol.strategy_at_root.items()},
            actionValues={m.uci(): v for m, v in (sol.action_values_at_root or {}).items()},
            residentRust=pool.uses_rust_state, strengthEvidence=False))
    finally:
        strategy.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['direct', 'worker'])
    parser.add_argument('--case')
    parser.add_argument('--seed', type=int)
    parser.add_argument('--output')
    args = parser.parse_args()
    plan = json.loads(PLAN.read_text())
    manifest = json.loads((ROOT / plan['installationManifest']).read_text())
    if args.mode:
        probe(args, manifest)
        return
    assert os.uname().nodename == 'sketch5.csail.mit.edu'
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    save(out / 'protocol.json', plan)
    verified = check_hashes(plan['expectedFilesSha256']) + check_hashes(manifest['expectedFilesSha256'])
    save(out / 'provenance.json', dict(verifiedFiles=verified, protocolSha256=sha(PLAN),
        installationManifestSha256=sha(ROOT / plan['installationManifest']),
        checkedAt=datetime.now(timezone.utc).isoformat()))
    start = time.monotonic()
    rows = []
    for index, case in enumerate(plan['cases']):
        pair = []
        for mode in ('direct', 'worker'):
            target = out / f'{index}-{mode}.json'
            command = [manifest['python'], str(Path(__file__).resolve()), '--mode', mode,
                       '--case', case, '--seed', str(1030101 + index), '--output', str(target)]
            with (out / f'{index}-{mode}.stdout').open('x') as stdout, (out / f'{index}-{mode}.stderr').open('x') as stderr:
                remaining = plan['hardWallSeconds'] - (time.monotonic() - start)
                assert remaining > 0
                run = subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=stderr,
                                     timeout=min(180, remaining))
            assert run.returncode == 0, (case, mode, run.returncode)
            pair.append(json.loads(target.read_text()))
        fields = ('config', 'flags', 'states', 'observationHistory', 'move', 'iterations',
                  'roots', 'nodes', 'value', 'policy', 'actionValues', 'residentRust')
        differences = [k for k in fields if pair[0][k] != pair[1][k]]
        row = dict(case=case, differences=differences, beliefSize=pair[0]['states'][-1]['size'],
                   move=pair[0]['move'], statesCompared=len(pair[0]['states']))
        rows.append(row)
        print(json.dumps(row), flush=True)
        if differences:
            break
    check_hashes(plan['expectedFilesSha256']); check_hashes(manifest['expectedFilesSha256'])
    save(out / 'summary.json', dict(comparisons=rows,
        passed=len(rows) == len(plan['cases']) and all(not r['differences'] for r in rows),
        elapsedSeconds=time.monotonic()-start, strengthEvidence=False,
        limitations=plan['limitations']))


if __name__ == '__main__':
    main()
