"""Expose the frozen guided player to the private transcript/restoration benchmark."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import sys

ROOT=Path(__file__).resolve().parents[2]


def transcript_controller(parent):
    class BufferedController(parent):
        collecting_in_play=False

        def accept(self, observations):
            for view in observations:
                old_ply=self.history.ply
                if old_ply>=0 and (old_ply%2==0)==self.side:
                    if self.own is None:
                        raise ValueError("Private restoration omitted an own move")
                    key=str(old_ply);uci=self.own.uci()
                    if key in self.actual_moves and self.actual_moves[key]!=uci:
                        raise ValueError("Wire move and restored action disagree")
                    self.actual_moves[key]=uci
                if not self.collecting_in_play:
                    # The ordinary guided play method appends live observations itself.
                    self.private_views.append(view)
                super().accept([view])

        def play(self,observations,clock,increment,fixed_iterations=None):
            self.collecting_in_play=True
            try:
                move,row=super().play(observations,clock,increment,fixed_iterations)
            finally:
                self.collecting_in_play=False
            if move is not None:
                row["nativeSearchBudget"]=row["budgetSeconds"]
                row["budgetSeconds"]=row["learnedWorldSearch"]["totalBudget"]
                previous = dict(self.actual_moves)
                assert previous.pop(str(row["ply"])) == move.uci()
                inputs = dict(observations=self.private_views, ownMoves=previous)
                encoded = json.dumps(inputs,sort_keys=True,separators=(",",":")).encode()
                row["guidedHistorySha256"] = hashlib.sha256(encoded).hexdigest()
            return move,row
    return BufferedController


def main():
    p=argparse.ArgumentParser()
    for k in ("payload","model","learner-python","metrics"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--seed",type=int,required=True)
    a=p.parse_args()
    payload=a.payload.resolve();learner_python=a.learner_python.absolute();weights=a.model.resolve()
    sys.path[:0]=[str(payload),str(payload/"correctness/source/src"),str(payload/"runtime/site-packages")]
    # Load each interface from its explicit path. The payload also has a benchmarks package.
    def load(name,file):
        spec=importlib.util.spec_from_file_location(name,ROOT/file)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module
    wire=load("guided_private_wire","benchmarks/plan_returns/world_search_actor.py")
    rpc=load("transcript_rpc","benchmarks/continuation_value/actor_v3.py")
    import arena_logging
    from benchmarks.misty_deadline_contract import adapter
    original=arena_logging.install
    def install(*args,**kwargs):
        from benchmarks.misty_catastrophe_shortcircuit import policy
        policy.Controller=transcript_controller(wire.attach(policy.Controller,learner_python,weights))
        return original(*args,**kwargs)
    arena_logging.install=install
    adapter.main=lambda:rpc.serve(adapter)
    sys.argv=[str(payload/"launch.py"),"--seed",str(a.seed),"--metrics",str(a.metrics)]
    runpy.run_path(sys.argv[0],run_name="__main__")


if __name__=="__main__":
    main()
