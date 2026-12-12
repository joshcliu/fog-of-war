"""Qualify the standalone Linux checkpoint after deferring native import until configuration."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.persistent_opponent import study
from benchmarks.persistent_opponent.build import ARCHIVE
from benchmarks.submission_composition.study import read, save, sha, unpack


def patch_archive(original, fixed):
    module = "persistent_opponent.py"
    manifest_key = "package-manifest.json"
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(fixed, "x") as dst:
        original_code = src.read(module).decode()
        early = "    from fow_rust import EqEngine\n"
        hook = "            EqEngine.enable_root_opponent_type()"
        assert original_code.count(early) == original_code.count(hook) == 1
        fixed_code = original_code.replace(early, "").replace(hook,
            "            from fow_rust import EqEngine\n"
            "            self._opponent_engine_class = EqEngine\n" + hook)
        fixed_code = fixed_code.replace("EqEngine.root_opponent_type_passes()", "self._opponent_engine_class.root_opponent_type_passes()").encode()
        manifest = json.loads(src.read(manifest_key))
        manifest["files"][module] = dict(bytes=len(fixed_code),sha256=hashlib.sha256(fixed_code).hexdigest())
        manifest["launcherRepairOf"] = sha(original)
        new_entries = {module: fixed_code, manifest_key: (json.dumps(manifest,indent=2)+"\n").encode()}
        for entry in src.infolist():
            dst.writestr(entry, new_entries.get(entry.filename) if entry.filename in new_entries else src.read(entry))
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(fixed) as dst:
        assert src.namelist() == dst.namelist()
        assert {n for n in src.namelist() if src.read(n) != dst.read(n)} == {module,manifest_key}


def wire(python, folder, metrics, seed):
    bot = referee.Bot([str(python), "-I", "-S", "-B", str(folder/"launch.py"),
                       "--metrics", str(metrics), "--seed", str(seed)], True, 180, 2)
    try:
        board = referee.FowBoard()
        bot.observe(referee.observation(board,True), 0)
        move, elapsed = bot.move(180)
        bot.proc.stdin.close()
        bot.proc.wait(timeout=10)
    finally:
        bot.close()
    row, = map(json.loads, metrics.read_text().splitlines())
    assert bot.proc.returncode == 0 and move in {m.uci() for m in referee.fow_moves(board)}
    assert row["error"] is None and row["move"] == move and row["kingGuard"]["completed"]
    return dict(move=move,seconds=elapsed,passes=(row.get("persistentOpponent") or {}).get("passes",0),
                iterations=row["iterations"])


def qualify_repair(plan, out):
    original = ROOT / plan["failedPackage"]
    weights = ROOT / plan["weights"]
    python = ROOT / plan["python"]
    work = ROOT / ".build" / plan["id"]
    work.mkdir(exist_ok=False)
    for name,digest in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert sha(ROOT/name) == digest,name
    failed = work / "failed"
    unpack(original, failed, plan["remoteHashes"][plan["failedPackage"]])
    try:
        wire(python, failed, out/"original-failure.jsonl", plan["preflightSeed"])
    except referee.BotFailure as exc:
        detail = getattr(exc,"private_diagnostics","")
        save(out/"reproduced-startup.json",dict(error=str(exc),detail=detail))
        assert "No module named 'fow_rust'" in detail
    else:
        raise AssertionError("Original startup failure did not reproduce")
    archive = out / ARCHIVE
    patch_archive(original, archive)
    parent = work / "parent"
    fixed = work / "candidate"
    unpack(ROOT/plan["parent"],parent,plan["parentSha256"])
    unpack(archive,fixed,sha(archive))
    for name,folder in (("parent",parent),("off",fixed),("on",fixed)):
        subprocess.run([python,"-B",Path(__file__).with_name("qualify.py"),folder/"correctness/native",name,weights,out/(name+".json")],
                       check=True,timeout=90)
    assert read(out/"parent.json") == read(out/"off.json")
    receipts = {}
    for name,folder in (("parent",parent),("candidate",fixed)):
        try:
            receipts[name] = wire(python,folder,out/(name+".jsonl"),plan["preflightSeed"])
        except referee.BotFailure as exc:
            save(out/(name+"-wire-failure.json"),dict(error=str(exc),detail=getattr(exc,"private_diagnostics","")))
            raise
        assert (receipts[name]["passes"]>0) == (name=="candidate")
    library, = (fixed/"correctness/native/fow_rust").glob("*.so")
    save(out/"qualification.json",dict(passed=True,archive=sha(archive),native=sha(library),model=sha(weights),
        bytes=archive.stat().st_size,oracle=read(out/"on.json"),wire=receipts,repairOf=sha(original)))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--plan",required=True,type=Path)
    config=read(cli.parse_args().plan)
    with patch.object(study,"build",qualify_repair):
        study.run(config)
