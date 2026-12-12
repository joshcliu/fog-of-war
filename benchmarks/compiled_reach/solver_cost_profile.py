"""Read existing RC4 timers after a normal decision on sealed private histories."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def probe(package, case, out):
    sys.path[:0] = [str(package), str(package/'correctness/native'), str(package/'correctness/source/src'),
                    str(package/'runtime/site-packages'), str(package/'vendor/mit-starter'), str(ROOT)]
    import chess
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    def save(path, value):
        with path.open('x') as handle:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.write('\n')
    x = json.loads(case.read_text())
    assert set(x) == {'side','seed','observations','ownMoves','clock'}
    import thp_policy
    thp_policy.configure(allow_unsupported=True)
    configure(package/'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    from benchmarks.misty_catastrophe_shortcircuit import patch as guard_patch
    from fow_chess import engine_v2
    import fow_bounded
    import fow_rust
    import hashlib
    for module in (guard_patch, engine_v2, fow_bounded, fow_rust, chess, thp_policy):
        assert Path(module.__file__).resolve().is_relative_to(package), module.__file__
    assert hashlib.sha256(Path(engine_v2.__file__).read_bytes()).hexdigest() == guard_patch.ENGINE_SHA256
    with startup_slot(out.parent/'slots', 1, out.with_suffix('.startup.jsonl'), out.stem):
        controller = Controller(x['side']=='white', x['seed'], catastrophe_shortcircuit=True)
    result = dict(case=str(case.relative_to(ROOT)), side=x['side'], ply=len(x['observations'])-1)
    try:
        expiry = time.monotonic()+120
        for i, view in enumerate(x['observations']):
            if str(i-1) in x['ownMoves']:
                controller.own = chess.Move.from_uci(x['ownMoves'][str(i-1)])
            controller.accept([view])
            controller.enum.advance(expiry)
            if not controller.enum.native.finished():
                save(out, dict(result, status='prefix_incomplete', reachedPly=i))
                return
        legal = set(controller.history.legal_moves())
        move, row = controller.play([], x['clock'], 2.)
        assert move in legal and move.uci() == row['move'] and row['error'] is None
        assert row['decisionSeconds'] <= row['budgetSeconds'] + .05
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        result.update(turn=row)
        if row['iterations']:
            sol = controller.strategy._engine.last_solution
            assert sol.iterations == row['iterations'] and sol.total_tree_nodes == row['treeNodes']
            assert sol.n_roots == len(row['roots'])
            times = sol.component_ms
            assert all(math.isfinite(v) and v >= 0 for v in times.values())
            denominator = 1000 * sol.elapsed_seconds
            assert 0 < denominator and 0 <= times['eq_pass'] <= denominator
            result.update(status='profiled', componentMs=times, solutionMs=denominator,
                          equilibriumShare=times['eq_pass']/denominator)
        else:
            result['status'] = 'no_search'
        save(out, result)
    finally:
        controller.close()


def main(plan_path):
    sys.path.insert(0,str(ROOT))
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.continual_search.startup_admission import audit
    from benchmarks.submission_composition.study import read, save, sha, unpack
    plan = read(plan_path)
    out = ROOT / plan['output']
    with compute_slot(plan['id']):
        out.mkdir()
        save(out/'protocol.json', plan)
        try:
            for name, digest in {**plan['hashes'], **plan['remoteHashes']}.items():
                assert sha(ROOT/name) == digest, name
            package = ROOT/plan['work']
            unpack(ROOT/plan['archive'], package, plan['remoteHashes'][plan['archive']])
            hw = hardware(plan['resources'], len(plan['cases']))
            save(out/'hardware.json',hw)
            slots=out/'slots'
            slots.mkdir()
            (slots/'0').touch()
            lanes=hw['lanes']
            def lane_work(index, lane):
                for i in range(index, len(plan['cases']), len(lanes)):
                    dest=out/f'profile-{i:02d}.json'
                    with dest.with_suffix('.log').open('x') as log:
                        subprocess.run(['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),
                            '-I','-S','-B',str(Path(__file__).resolve()),'--probe',str(package),str(ROOT/plan['cases'][i]),str(dest)],
                            stdout=log,stderr=subprocess.STDOUT,cwd=ROOT,check=True,timeout=260,
                            env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=''))
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                futures=[pool.submit(lane_work,i,lane) for i,lane in enumerate(lanes)]
                for future in futures:
                    future.result()
            startup=audit(sorted(out.glob('profile-*.startup.jsonl')),1)
            assert startup['initializations']==len(plan['cases'])
            save(out/'startup-audit.json',startup)
            results=[read(p) for p in sorted(out.glob('profile-*.json'))]
            assert len(results)==len(plan['cases'])==24
            profiled=[r for r in results if r['status']=='profiled']
            median_share=median(r['equilibriumShare'] for r in profiled) if profiled else None
            save(out/'review.json',dict(cases=len(results),profiled=len(profiled),medianShare=median_share,
                coverageComplete=len(profiled)==len(results),developmentTrigger=len(profiled)==len(results) and median_share>.5,
                strengthGames=0,lanes=len(lanes)))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)))
            raise


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--plan',type=Path)
    action.add_argument('--probe',nargs=3,type=Path)
    args=parser.parse_args()
    if args.plan:
        main(args.plan)
    else:
        probe(*args.probe)
