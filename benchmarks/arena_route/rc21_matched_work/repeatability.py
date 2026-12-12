"""Controlled qualification-only test of evaluator concurrency with the sealed v2 packages."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys

from comparison import COLORS, seeds, sha256
from lab import continuation_pairs
from runtime import BASE, TARGET, OPPONENT, load_fork, make_seat
from types import SimpleNamespace

ORIGINAL = BASE / "runs/rc21-matched-work-20261202-v2/lab-build"
HERE = Path(__file__).resolve().parent
PROFILES = {"legacy": {"FOW_BELIEF_THREADS":"1","FOW_ENGINE_SECONDS":"30"},
            "serial":{"FOW_BELIEF_THREADS":"1","FOW_ENGINE_SECONDS":"30","FOW_WORKERS":"1"}}


def main(profile, color):
    if profile not in PROFILES or color not in COLORS:
        raise ValueError((profile,color))
    fork=load_fork(ORIGINAL)
    f=fork.family
    d=HERE / f"{profile}-{color}"
    d.mkdir()
    values=[v+6_020_000 for v in seeds(0,color)]
    try:
        with ExitStack() as scope:
            seats=[make_seat(fork,ORIGINAL,TARGET if c==color else OPPONENT,c,seed,4,scope,PROFILES[profile])
                   for c,seed in zip(COLORS,values)]
            g=f.Game()
            while True:
                side=g.seat
                row,failed=f.decide(g,seats)
                if failed:
                    raise ValueError(("Qualification prefix failed",failed))
                if side==COLORS.index(color) and row["decision"]==3:
                    break
                if f.commit(g,row):
                    raise ValueError("Illegal qualification move")
            fork.save(d/"origin.json",dict(seed=values,row=row,clocks=g.clocks,build=sha256(ORIGINAL/"build.json")))
            out=continuation_pairs(fork,SimpleNamespace(color=color,pair=0),d,g,seats,row,
                                   {"paired":row["move"],"independent":row["move"]},0.,True)
            fork.save(d/"result.json",dict(profile=profile,color=color,resumes=out,settings=PROFILES[profile]))
    except Exception as exc:
        fork.save(d/"error.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    main(*sys.argv[1:])
