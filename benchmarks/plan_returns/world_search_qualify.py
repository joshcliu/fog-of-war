"""Qualify the exact learner and simulation code on authentic native training transcripts."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT / "vendor/mit-starter")]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.apprentice_world_search import WorldSearch
from research.joint_history_player import PrivateHistory
from referee import FowBoard, observation, fow_moves

PLAN = ROOT / "benchmarks/plans/apprentice-world-search-2026-11-16-v1.json"


def qualify():
    spec = read(PLAN)
    path = ROOT / spec["weights"]
    assert sha(path) == spec["sha256"]
    torch.set_num_threads(1)
    model = WorldSearch(path)
    seat = PrivateHistory(True)
    board = FowBoard()
    seat.observe(observation(board, True))
    menu = sorted(fow_moves(board), key=lambda m:m.uci())
    a,b = model.evaluate([(seat, menu), (seat,menu[:3])])
    c, = model.evaluate([(seat, menu[:3])])
    assert np.allclose(a[0][:3],b[0],atol=1e-5) and np.allclose(b[0],c[0],atol=1e-5) and abs(b[1]-c[1])<1e-5
    sources = read(ROOT/"results/local-private-search-apprentice-data-2026-11-16-v1/sources.json")["train"]
    records = []
    for game in sources[:16]:
        folder = ROOT/game["path"]
        for side in ("white","black"):
            file = folder/side/"private-rpc.jsonl"
            if not file.exists():
                continue
            private = read(folder/(side+"-private.json"))
            for line in file.open():
                msg = json.loads(line)["value"]
                row = msg.get("row") or {}
                guard = row.get("kingGuard") or {}
                ply = row.get("ply",-1)
                if ply < 12 or row.get("source") != "search" or not guard.get("completed") or len(set(row["roots"])) < 4 or guard.get("changed"):
                    continue
                packet = dict(views=private["observations"][:ply+1], own={k:v for k,v in private["ownMoves"].items() if int(k)<ply},
                              white=side=="white",ply=ply,native=row["move"],source="search",digest=row["digest"],
                              counts=guard["counts"],values=guard["values"],roots=row["roots"])
                result = model.choose(packet)
                if result["mode"] != "world-search":
                    continue
                assert result["move"] in result["roll"] and result["worlds"] == 4
                assert model.choose(dict(packet,roots=packet["roots"][::-1])) == result
                assert model.choose(dict(packet,roots=[]))["move"] == packet["native"]
                emergency = model.choose(dict(packet,source="emergency",values={},roots=[],counts={}))
                assert emergency["mode"] == "private-policy" and emergency["move"] in msg["legal"]
                records.append((packet,result,game["id"],side))
                break
        if len(records)>=8:
            break
    assert len(records)>=8 and {s for _,_,_,s in records} == {"white","black"}
    process = subprocess.run([sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/world_search_actor.py"),
                              "--worker","--model",str(path)],input="".join(json.dumps(q)+"\n" for q,*_ in records),
                             text=True,capture_output=True,timeout=40,check=True)
    replies = list(map(json.loads,process.stdout.splitlines()))
    assert replies == [{"ready":True}]+[dict(ply=q["ply"],**r) for q,r,*_ in records]
    out = ROOT/"results/local-apprentice-world-search-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    save(out/"qualification.json",dict(passed=True,checkpoint=sha(path),plan=sha(PLAN),
         code={k:sha(ROOT/k) for k in ("research/apprentice_world_search.py","benchmarks/plan_returns/world_search_actor.py")},
         cases=[dict(id=g,side=s,ply=q["ply"],native=q["native"],**r) for q,r,g,s in records]))
    print("Qualified",len(records),"cases;",sum(q["native"]!=r["move"] for q,r,*_ in records),"different moves")


if __name__ == "__main__":
    with compute_slot("qualify apprentice world search on disjoint training origins"):
        qualify()
