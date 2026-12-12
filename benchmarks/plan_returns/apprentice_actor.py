"""Fogitos search apprentice using the official stdin/stdout playing protocol."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import torch
from research.search_apprentice import ApprenticeSeat


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--metrics",type=Path,required=True)
    args=parser.parse_args()
    torch.set_num_threads(1)
    with args.metrics.open("x",buffering=1) as log:
        if sys.stdin.readline().strip()!="fow":
            raise ValueError("Expected MIT handshake")
        side,base,increment=sys.stdin.readline().split()
        assert side in ("w","b") and float(base)>0 and float(increment)>=0
        actor=ApprenticeSeat(side=="w",args.model)
        print("ready",flush=True)
        for raw in sys.stdin:
            line=raw.strip()
            if line in ("","quit"):
                return
            if len(line)==64 and set(line)<=set("?-PNBRQKpnbrqk"):
                actor.history.observe(line)
            else:
                assert float(line)>0
                move,row=actor.choose()
                actor.history.record_move(move)
                log.write(json.dumps(dict(move=move.uci(),ply=actor.history.ply,**row))+"\n")
                print("move "+move.uci(),flush=True)


if __name__=="__main__":
    main()
