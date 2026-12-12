"""A fresh, equal-clock match between two 128-root Fogitos packages."""
import argparse
from collections import Counter
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.compiled_reach import wide_matches as prev
from benchmarks.compiled_reach.wide_linux import ADAPTER
from benchmarks.live_belief import matches, study as live
from benchmarks.misty_goal_roster import match as roster
from benchmarks.opponent_slip.native import replace
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import read, save, sha, unpack

ARCHIVE = "fogitos-stratified-roots-128-rc1.zip"
ENGINE = "correctness/source/src/fow_chess/engine_v2.py"
MODULE = "correctness/source/src/fow_chess/root_strata.py"


def build(plan, out):
    path = ROOT/plan["archives"]["release"]
    target = out/ARCHIVE
    with ZipFile(path) as src, ZipFile(target, "x") as dst:
        manifest = index(src)
        call = "            fens = self.enumerator.sample_root_fens(n=i_sample_size, rng=self.rng)"
        engine = replace(src.read(ENGINE).decode(), call,
            "            from .root_strata import sample\n"
            "            fens = sample(self.enumerator, i_sample_size, self.rng, self.perspective, _bounded.CURRENT)")
        hook = "        row['wideRefinement']"
        adapter = replace(src.read(ADAPTER).decode(), hook,
            "        row['rootStrata'] = getattr(turn, 'root_strata', None)\n" + hook)
        changes = {ENGINE:engine.encode(), ADAPTER:adapter.encode(),
                   MODULE:Path(__file__).with_name("root_strata.py").read_bytes(),
                   "launch.py":replace(src.read("launch.py").decode(),manifest["candidate"],plan["labels"]["wide"]).encode()}
        assert MODULE not in manifest["files"] and manifest["candidate"] == plan["labels"]["release"]
        for name,data in changes.items():
            compile(data, name, "exec")
            manifest["files"][name] = dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=plan["labels"]["wide"],baseArchiveSha256=sha(path),arenaValidated=False)
        changes["package-manifest.json"] = (json.dumps(manifest,indent=2)+"\n").encode()
        for entry in src.infolist():
            dst.writestr(copy(entry), changes[entry.filename] if entry.filename in changes else src.read(entry))
        info = copy(src.getinfo(ENGINE))
        info.filename = MODULE
        dst.writestr(info,changes[MODULE])
    package = out/"wide/package"
    digest = sha(target)
    unpack(target,package,digest)
    tested = subprocess.run([ROOT/plan["python"], "-B", Path(__file__).with_name("strata_qualification.py"),
                             package/"correctness/source/src"], capture_output=True, text=True, check=True)
    qualified = json.loads(tested.stdout)
    qualification = wire(ROOT/plan["python"],package,out/"wire.jsonl",plan["wireSeed"])
    record, = prior.metrics(out/"wire.jsonl")
    assert record["rootStrata"]["mode"] == "all" and record["wideRefinement"]["requested"] == 128
    receipt = dict(archive=digest,parent=sha(path),sampler=qualified,wire=qualification)
    save(out/"qualification.json",receipt)
    return receipt


def audit(replay, groups, game, specs, clock):
    assert not game["failure"] and not replay.get("failedSide")
    assert game["result"] == replay["result"] and game["reason"] == replay["reason"]
    assert game["plies"] == len(replay["frames"])-1 and game["result"] in ("1-0","0-1","1/2-1/2")
    white, black = (0,1) if game["color"] == "white" else (1,0)
    expected = .5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(white==0))
    assert game["score"] == expected
    roster.replay_truth(replay,clock)
    report = roster.audit_game(replay,{"white":groups[white],"black":groups[black]},
                               {"white":specs[white],"black":specs[black]},clock)
    for rows in groups:
        for r in rows:
            assert r["catastropheShortcircuit"]["enabled"] and r["error"] is None
            assert len(set(r["roots"])) == len(r["roots"]) <= min(128,r["currentWorlds"])
            assert r["currentWorlds"]<=262144 and r["treeNodes"]<=8192
            assert r["uci"]["hardKills"] == r["uci"]["restarts"] == 0
            assert all(g["completed"] or g["input"]==g["output"] for g in r["guards"])
    return report


def activation(rows,arm):
    counts = Counter(prev.activation(rows,"wide"))
    for r in rows:
        assert ("rootStrata" in r) == (arm=="wide")
        if arm=="wide" and r["rootStrata"]:
            s = r["rootStrata"]
            assert s["mode"] in ("all","reserve","stratified")
            if s["mode"]=="stratified":
                assert 128 < s["scanned"] == min(1024,r["currentWorlds"])
            counts[s["mode"]]+=1
    return dict(counts)


def summary(plan,games):
    result = prev.summarize(plan,games)
    counts = Counter()
    for g in games:
        if g["stage"]=="population":
            counts.update(read(ROOT/plan["output"]/"wide"/g["id"]/"game/activation.json"))
    result["stratifiedDecisions"] = counts["stratified"]
    result["reserveDecisions"] = counts["reserve"]
    result["eligibleForConfirmation"] &= counts["stratified"] >= 24
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),"wide",ARCHIVE,build,lambda rows:summary(plan,rows))
    else:
        with patch.object(live,"strict_audit",audit), patch.object(roster,"closed_audit",live.audited_result), patch.object(prior,"activation",activation):
            prior.game(plan,args.game)
