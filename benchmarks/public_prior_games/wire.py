"""Private protocol entry, using the qualified native and frozen v5 Python tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    started = time.monotonic()
    p = argparse.ArgumentParser()
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--mode',choices=['uniform','learned'],required=True)
    p.add_argument('--metrics',type=Path,required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    payload = ROOT/plan['opponent']['root']; candidate = ROOT/plan['build']/'candidate'
    sys.path[:0] = [str(candidate/'native'),str(candidate/'source/src'),str(payload),
                   str(payload/'runtime/site-packages'),str(ROOT)]
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    from benchmarks.public_prior_games.controller import Controller
    import fow_rust.fow_rust as native
    model = ROOT/plan['model']
    with a.metrics.with_suffix('.startup.jsonl').open('x') as startup:
        def stage(label):
            startup.write(json.dumps(dict(stage=label,seconds=time.monotonic()-started))+'\n');startup.flush()
        startup.write(json.dumps(dict(native=str(Path(native.__file__).resolve()),
            nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
            modelSha256=hashlib.sha256(model.read_bytes()).hexdigest(),mode=a.mode,seed=a.seed))+'\n')
        stage('imports')
        assert sys.stdin.readline().strip()=='fow'
        color,base,increment=sys.stdin.readline().split(); assert color in ('w','b')
        controller=Controller(color=='w',a.seed,model,a.mode,plan['mixture'],stage)
        try:
            with a.metrics.open('x') as metrics:
                stage('ready');print('ready',flush=True);pending=[]
                for line in sys.stdin:
                    text=line.strip()
                    if len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                        pending.append(text);continue
                    private=list(pending);clock=float(text)
                    try: move,row=controller.play(pending,clock,float(increment))
                    except BaseException as exc:
                        metrics.write(json.dumps(dict(exception=repr(exc),inputClockSeconds=clock,privateInputs=private))+'\n')
                        metrics.flush();raise
                    pending.clear();row.update(privateInputs=private,wireVersion='public-prior-v1')
                    metrics.write(json.dumps(row)+'\n');metrics.flush()
                    print('move '+move.uci(),flush=True)
        finally:controller.close()


if __name__=='__main__':main()
