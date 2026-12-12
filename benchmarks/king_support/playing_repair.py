"""Qualify the modified engine file for the existing strict catastrophe-guard identity check."""
import argparse
import ast
from copy import copy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_support import playing_build as original
from benchmarks.king_support.games import activation, summarize
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import read,sha

FIRST="sketch5-king-support-games-2026-11-17-rc1"
ID=FIRST+"-package2"
GUARD="benchmarks/misty_catastrophe_shortcircuit/patch.py"
original_compose=original.compose


def guard_tree(source):
    tree=ast.parse(source)
    return next(ast.dump(m) for c in tree.body if isinstance(c,ast.ClassDef) and c.name=="EngineV2"
                for m in c.body if isinstance(m,ast.FunctionDef) and m.name=="_catastrophe_prune")


def compose(parent, target):
    with TemporaryDirectory(dir=target.parent) as tmp:
        scratch=Path(tmp)/original.ARCHIVE
        digest=original_compose(parent,scratch)
        assert digest==read(ROOT/"benchmarks/plans"/(FIRST+".json"))["expectedArchive"]
        with ZipFile(parent) as old, ZipFile(scratch) as candidate, ZipFile(target,"x") as dest:
            before,after=old.read(original.ENGINE),candidate.read(original.ENGINE)
            assert guard_tree(before)==guard_tree(after)
            extra=(b"            import king_support, king_posterior\n"
                   b"            fens = king_support.choose(self, _bounded.CURRENT, fens, king_posterior._active)\n")
            assert after.count(extra)==1 and after.replace(extra,b"")==before
            assert old.read(GUARD)==candidate.read(GUARD)
            guard=replace(candidate.read(GUARD).decode(),sha256(before).hexdigest(),sha256(after).hexdigest()).encode()
            manifest=index(candidate)
            manifest["files"][GUARD]=dict(bytes=len(guard),sha256=sha256(guard).hexdigest())
            manifest.update(previousPreflightArchive=digest)
            changes={GUARD:guard,"package-manifest.json":(json.dumps(manifest,indent=2)+"\n").encode()}
            for entry in candidate.infolist():
                dest.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else candidate.read(entry))
    with ZipFile(target) as final:
        assert final.testzip() is None and index(final)==manifest
    return sha(target)


def register():
    file=Path("benchmarks/plans")/(FIRST+".json")
    old=read(ROOT/file)
    failed=ROOT/old["output"]
    assert read(failed/"failure.json") and not (failed/"attempts.jsonl").exists()
    assert not list(failed.glob("*/*/game/summary.json"))
    p=dict(old)
    p.update(id=ID,output="results/"+ID,runner=str(Path(__file__).relative_to(ROOT)),
             registeredAt=datetime.now(timezone.utc).isoformat(),
             amendment="First startup stopped in the guard's whole-file SHA assertion before any strength or safety game. Rebuild from hash-identical first archive. Assert the only engine difference is the two root-selection statements, verify guard AST equality, and update only its expected engine digest and the package manifest. Keep all original, unused game seeds, decisions, resources and gates.")
    p["hashes"]={**old["hashes"],p["runner"]:sha(Path(__file__)),str(file):sha(ROOT/file)}
    p["expectedArchive"]=compose(ROOT/p["archives"]["rerank"],ROOT/"dist/fogitos-king-support-rc1-package2.zip")
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as f:
        json.dump(p,f,indent=2);f.write("\n")
    print(p["expectedArchive"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--game",type=int)
    parser.add_argument("--register",action="store_true")
    args=parser.parse_args()
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
    if args.register:
        with compute_slot("freeze audited engine identity for King Support RC1"):
            register()
    else:
        plan=read(args.plan)
        if args.game is None:
            with patch.object(original,"compose",compose):
                matches.run(plan,args.plan.resolve(),"support",original.ARCHIVE,original.build,lambda rows:summarize(plan,rows))
        else:
            with patch.object(roster,"closed_audit",audited_result), patch.object(prior,"activation",activation):
                prior.game(plan,args.game)
