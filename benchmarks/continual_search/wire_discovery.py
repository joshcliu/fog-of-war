"""Isolated protocol entry point for the qualified within-turn discovery controller."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    started=time.monotonic()
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--stockfish',type=Path,required=True)
    parser.add_argument('--metrics',type=Path,required=True)
    parser.add_argument('--directed',action='store_true')
    args=parser.parse_args()
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(args.stockfish.resolve(),enabled=True)
    from benchmarks.continual_search.controller_discovery_capacity import Controller
    import fow_rust.fow_rust as native
    assert hasattr(native.EqEngine,'continual_condition')
    args.metrics.parent.mkdir(parents=True,exist_ok=True)
    with args.metrics.with_suffix('.startup.jsonl').open('x') as startup:
        def stage(label):
            startup.write(json.dumps(dict(stage=label,seconds=time.monotonic()-started))+'\n');startup.flush()
        stage('arguments')
        startup.write(json.dumps(dict(native=str(Path(native.__file__).resolve()),
            nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
            directed=args.directed,seed=args.seed))+'\n');startup.flush()
        if sys.stdin.readline().strip()!='fow':raise ValueError('Expected fow handshake')
        color,base,increment=sys.stdin.readline().split()
        if color not in ('w','b'):raise ValueError('Invalid side')
        stage('handshake')
        # Keep the ordinary13second internal initialization limit. No relaxed
        # research startup or phase/oracle work is added to this playing bot.
        controller=Controller(color=='w',args.seed,directed=args.directed,stage=stage)
        try:
            with args.metrics.open('x') as metrics:
                stage('ready');print('ready',flush=True);pending=[]
                for line in sys.stdin:
                    text=line.strip()
                    if len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                        pending.append(text);continue
                    private_inputs=list(pending);clock=float(text)
                    try:move,row=controller.play(pending,clock,float(increment))
                    except BaseException as exc:
                        metrics.write(json.dumps(dict(exception=repr(exc),inputClockSeconds=clock,
                            privateInputs=private_inputs,search=dict(controller.session.report)))+'\n')
                        metrics.flush();raise
                    pending.clear()
                    row.update(inputClockSeconds=clock,privateInputs=private_inputs,
                        directed=args.directed,wireVersion='discovery-v1')
                    metrics.write(json.dumps(row)+'\n');metrics.flush()
                    if move is None:raise RuntimeError('Terminal state received a move request')
                    print('move '+move.uci(),flush=True)
        finally:controller.close()


if __name__=='__main__':main()
