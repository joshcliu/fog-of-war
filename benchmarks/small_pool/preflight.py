"""Qualify width boundaries and the real release and candidate Linux entry points."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.small_pool.build import NAME, OUT, PARENT, build
from benchmarks.small_pool.policy import requested
from benchmarks.submission_composition.study import read, save, sha, unpack
from benchmarks.compute_slot import compute_slot
import referee


def contracts():
    turn = SimpleNamespace(search_deadline=2.,endpoint=8,digest="test")
    enum = SimpleNamespace(uses_rust_state=True,native=SimpleNamespace(scheduling_stats=lambda:(0,0,0)))
    checks = []
    def validate(s):
        assert s is enum.snapshot
        checks.append(s.size)
    enum.validate = validate
    for n in (0,1,32,33,47,64,65,262144):
        enum.snapshot = SimpleNamespace(size=n,endpoint=8,digest="test",coverage="exact")
        assert requested(enum,turn,32,False,1.) == (n if 33<=n<=64 else 32)
    enum.snapshot.size=48
    assert requested(enum,turn,32,True,1.)==requested(enum,turn,32,False,1.8)==32
    enum.snapshot.coverage="partial"
    assert requested(enum,turn,32,False,1.)==32
    enum.snapshot.coverage="exact"
    enum.snapshot.endpoint=7
    assert requested(enum,turn,32,False,1.)==32
    enum.snapshot.endpoint=8
    enum.native.scheduling_stats=lambda:(0,0,1)
    assert requested(enum,turn,32,False,1.)==32
    assert checks==[33,47,64]
    return checks


def qualify(plan):
    folder = ROOT/"results"/(plan["id"]+"-preflight")
    folder.mkdir()
    checks = contracts()
    assert build()==plan["archiveSha256"]
    receipts = {}
    board = referee.FowBoard()
    for label,archive in (("release",PARENT),("candidate",OUT)):
        dest = folder/label
        unpack(archive,dest,sha(archive))
        metrics = folder/(label+".jsonl")
        command = [str(ROOT/plan["python"]),"-I","-S","-B",str(dest/"launch.py"),
                   "--metrics",str(metrics),"--seed",str(plan["preflightSeed"])]
        bot = referee.Bot(command,True,180,2)
        try:
            bot.observe(referee.observation(board, True),0)
            move,elapsed = bot.move(180)
        finally:
            bot.close()
        row, = map(json.loads,metrics.read_text().splitlines())
        assert row["move"]==move and row["error"] is None and row["kingGuard"]["completed"]
        assert not row.get("smallPool")
        receipts[label] = {k:row[k] for k in ("move","source","policyAction","digest","endpoint","currentWorlds")}
        if label=="candidate":
            assert read(metrics.with_suffix(".launch.json"))["candidate"]==NAME
    assert receipts["release"]==receipts["candidate"]
    save(folder/"qualification.json",dict(passed=True,widths=checks,receipts=receipts,archive=sha(OUT)))


if __name__=="__main__":
    with compute_slot("small pool Linux release protocol qualification"):
        qualify(read(sys.argv[1]))
