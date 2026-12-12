"""Collect matched on-policy training data and fit two training-only baselines."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import json
import multiprocessing
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.private_teacher.collect import replace


def init(plan, lane_queue):
    global worker_plan, worker_model
    os.sched_setaffinity(0, lane_queue.get())
    import torch
    from research.selfplay.bot import load
    torch.set_num_threads(1)
    worker_plan = plan
    worker_model = load(ROOT / plan['model'])


def timed_out(*_):
    raise TimeoutError('Reached the registered per-game wall limit')


def work(spec):
    from benchmarks.student_outcomes.rollouts import collect
    plan = worker_plan
    out = ROOT / plan['output']
    directory = out / f"game-{spec['index']:04d}"
    directory.mkdir(exist_ok=False)
    signal.signal(signal.SIGALRM,timed_out)
    signal.alarm(plan['gameWallSeconds'])
    try:
        start = time.monotonic()
        row = collect(plan, spec, worker_model, directory, out/'startup-slots')
        save(directory/'game.json', row)
        result = dict(spec=spec, result=row['result'], reason=row['reason'], sources=row['sources'],
                      plies=len(row['moves']), decisions=len(row['studentChoices']), clocks=row['clocks'],
                      seconds=time.monotonic()-start, cpus=sorted(os.sched_getaffinity(0)),
                      pid=os.getpid(), sha256=sha(directory/'game.json'))
        save(directory/'summary.json', result)
        return result
    except BaseException as exc:
        save(directory/'failure.json',dict(error=repr(exc)))
        raise
    finally:
        signal.alarm(0)


def run(path):
    import torch
    from benchmarks.student_outcomes.learn import audit_and_encode, fit
    from research.selfplay.bot import load
    torch.set_num_threads(1)
    plan = json.loads(path.read_text())
    assert plan['status']=='registered'
    out = ROOT / plan['output']
    with compute_slot(plan['id']):
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        pins = dict(plan['hashes'], **plan['remoteHashes'])
        payload = ROOT / plan['payload']
        manifest = json.loads((payload/'package-manifest.json').read_text())
        for name,spec in manifest['files'].items():
            source = payload/name
            assert source.resolve().is_relative_to(payload.resolve())
            pins[str(source.relative_to(ROOT))] = spec['sha256']
        def verify():
            for name, digest in pins.items():
                if sha(ROOT/name)!=digest:
                    raise ValueError('Input changed: '+name)
        failed = True
        try:
            verify()
            save(out/'input-pins.json',pins)
            hw = hardware(plan)
            save(out/'hardware.json',hw)
            locks = out/'startup-slots'
            locks.mkdir()
            for i in range(2):
                (locks/str(i)).touch(exist_ok=False)
            ctx = multiprocessing.get_context('spawn')
            lanes = ctx.Queue()
            for lane in hw['lanes']:
                lanes.put(lane)
            pending = iter(plan['games'])
            completed = []
            failed_games = []
            with ProcessPoolExecutor(max_workers=hw['workers'],mp_context=ctx,
                                     initializer=init,initargs=(plan,lanes)) as pool:
                active = {}
                def admit():
                    spec = next(pending,None)
                    if spec is not None:
                        active[pool.submit(work,spec)] = spec['index']
                for _ in hw['lanes']:
                    admit()
                while active:
                    done,_ = wait(active, return_when=FIRST_COMPLETED)
                    for task in done:
                        index = active.pop(task)
                        try:
                            completed.append(task.result())
                        except Exception as exc:
                            failed_games.append(dict(index=index,error=repr(exc)))
                    replace(out/'progress.json',dict(stage='collection',completed=len(completed),
                        failures=failed_games,byOpponent=dict(Counter(r['spec']['opponent'] for r in completed)),
                        active=sorted(active.values())))
                    if not failed_games:
                        for _ in done:
                            admit()
            assert not failed_games and len(completed)==len(plan['games'])
            model = load(ROOT/plan['model'])
            rows = []
            for info in sorted(completed,key=lambda row:row['spec']['index']):
                game = out/f"game-{info['spec']['index']:04d}"/'game.json'
                assert sha(game)==info['sha256']
                row = json.loads(game.read_text())
                assert row['spec'] == plan['games'][info['spec']['index']]
                rows.append(audit_and_encode(model,row))
            returns = Counter(g['target'] for g in rows if g['spec']['split']=='train')
            under_study = sum(len(g['turns']) for g in rows)
            eligible = all(returns[v]>=10 for v in (-1.,1.))
            save(out/'collection.json',dict(games=len(rows),decisions=under_study,trainReturns=dict(returns),
                 validForComparison=eligible,failures=0,summaries=completed))
            if eligible:
                replace(out/'progress.json',dict(stage='critic and actor comparison',completed=len(rows),failures=[]))
                fit(rows,model,plan,out)
            verify()
            failed=False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise
        finally:
            save(out/'terminal.json',dict(failed=failed,completedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    run(parser.parse_args().plan)
