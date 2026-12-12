"""Exercise frozen old/new networks on the official wire and the learned search subprocess."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import torch
from referee import run_match
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.plan_returns.world_search_experience import STUDY
from benchmarks.submission_composition.study import read,save,sha
from research.apprentice_world_search import WorldSearch
from research.search_apprentice import ApprenticeSeat


def main():
    plan = read(ROOT/"benchmarks/plans/on-policy-search-distillation-2026-11-16-v1.json")
    origin = ROOT/"results"/plan["id"]
    paths = [ROOT/plan["parent"],origin/"mixed.pt"]
    frozen = read(origin/"frozen.json")
    assert list(map(sha,paths))==[frozen["original"],frozen["checkpoints"]["mixed"]["sha256"]]
    with compute_slot("verify standalone distilled player and world-search subprocess"):
        out = ROOT/"results/local-on-policy-distilled-wire-2026-11-16-v1"
        out.mkdir(exist_ok=False)
        torch.set_num_threads(1)
        games = []
        for game in range(2):
            weights = [paths[(s+game)%2] for s in range(2)]
            folder=out/f"game-{game}"
            folder.mkdir()
            cmds=[[sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/apprentice_actor.py"),
                   "--model",str(w),"--metrics",str(folder/f"seat-{i}.jsonl")] for i,w in enumerate(weights)]
            replay = run_match(*cmds,base=30.,increment=1.,max_plies=512,match_id=f"distilled-wire-{game}")
            save(folder/"replay.json",replay)
            assert not replay.get("failedSide") and not replay["warnings"] and replay["reason"]!="Move limit reached"
            replay_truth(replay,dict(base=30.,increment=1.,maxPlies=512))
            audit_startup(replay)
            for i,w in enumerate(weights):
                seat=ApprenticeSeat(i==0,w)
                side=("white","black")[i]
                moves=[json.loads(l)["move"] for l in (folder/f"seat-{i}.jsonl").open()]
                for ply,(before,after) in enumerate(zip(replay["frames"],replay["frames"][1:])):
                    seat.history.observe(before[side])
                    if ply%2==i:
                        move,_=seat.choose()
                        assert move.uci()==moves[ply//2]==after["move"]
                        seat.history.record_move(move)
            games.append(dict(plies=len(replay["frames"])-1,result=replay["result"],reason=replay["reason"],mixedWhite=bool(game)))

        engine=WorldSearch(paths[1])
        cases=read(ROOT/plan["origins"]/"cases.json")
        packets=[]
        for case in list(cases.values())[:8]:
            side=case["side"]
            history=read(ROOT/plan["origins"]/case["id"]/(side+"-private.json"))
            rows=(ROOT/"results"/STUDY/case["id"]/"game/actor.jsonl").open()
            with rows:
                row=next(r for r in map(json.loads,rows) if r["ply"]==case["ply"])
            guard=row["kingGuard"]
            packets.append(dict(views=history["observations"],own=history["ownMoves"],white=side=="white",ply=case["ply"],
                native=case["actions"][0],source=row["source"],digest=row["digest"],counts=guard["counts"],
                values=guard["values"],roots=row["roots"]))
        ordinary=[dict(ply=packet["ply"],**engine.choose(packet)) for packet in packets]
        cmd=[sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/world_search_actor.py"),"--worker","--model",str(paths[1])]
        proc=subprocess.run(cmd,input="".join(json.dumps(p)+"\n" for p in packets),text=True,capture_output=True,timeout=60,check=True)
        assert list(map(json.loads,proc.stdout.splitlines()))==[{"ready":True},*ordinary]
        assert any(r["mode"]=="world-search" for r in ordinary)
        save(out/"review.json",dict(developmentOnly=True,wireGames=games,helperChecks=len(packets),
            modes=[r["mode"] for r in ordinary],weightsSha256=sha(paths[1]),passed=True))
        print(games,"helper checks",len(packets))


if __name__=="__main__":
    main()
