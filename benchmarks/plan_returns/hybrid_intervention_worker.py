"""Force one sealed move, then let the same world-search player make all future decisions."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.correction_returns import branch
from benchmarks.submission_composition.study import read,save


def command(p,seed,metrics):
    return [str(ROOT/p["nativePython"]),"-I","-S","-B",str(ROOT/"benchmarks/plan_returns/world_search_rpc.py"),
            "--payload",str(ROOT/p["payload"]),"--model",str(ROOT/p["weights"]),"--learner-python",str(ROOT/p["python"]),
            "--seed",str(seed),"--metrics",str(metrics)]


def run(p,case,job,folder):
    native=branch.Actor
    def actor(settings,side,seed,directory,admission):
        if side==case["side"]:
            return branch.ResolveActor(command(p,seed,directory/"metrics.jsonl"),side,directory,admission)
        return native(settings,side,seed,directory,admission)
    with patch.object(branch,"Actor",actor):
        return branch.run(p,case,job,folder)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path);parser.add_argument("index",type=int)
    a=parser.parse_args();p=read(a.plan);j=p["jobs"][a.index]
    folder=ROOT/p["output"]/f"branch-{a.index:04d}"
    save(folder/"result.json",run(p,p["cases"][str(j["parent"])],j,folder))
