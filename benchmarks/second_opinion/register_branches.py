"""Freeze every disagreement in the original clean cohort, or every switch after a clean packaged gate."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha


def register(packaged):
    name="second-opinion-switch-branches" if packaged else "independent-search-disagreements"
    source="second-opinion-checkpoint-2026-11-14-v1" if packaged else "compiled-second-look-synced-2026-11-14-rc3"
    directory=ROOT/"results"/("sketch5-"+source)
    old=read(directory/"protocol.json")
    gate=read(directory/"gate.json")
    assert gate["passed"]
    identifier="sketch5-"+name+"-2026-11-14-v1"
    prior="benchmarks/plans/sketch5-survival-continuations-2026-11-14-v1.json"
    original=read(ROOT/prior)
    plan={k:original[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds","wallSeconds","resources","resourceProfile","gpus")}
    pins={k:v for k,v in original["hashes"].items() if k.endswith(".py") or k==original["rosterPlan"]}
    remote={k:v for k,v in original["remoteHashes"].items() if k.startswith(original["payload"]+"/") or "installation-manifest" in k}
    for f in [prior,"benchmarks/second_opinion/continuations.py",str(Path(__file__).resolve().relative_to(ROOT))]:
        pins[f]=sha(ROOT/f)
    for f in [directory/"protocol.json",directory/"gate.json"]:
        remote[str(f.relative_to(ROOT))]=sha(f)
    discovery="results/local-"+name+"-2026-11-14-v1"
    selected=sorted((r for r in gate["cases"] if r.get("switched") if r.get("usable")),key=lambda r:r["index"]) if packaged else sorted(
        (r for r in gate["cases"] if r.get("usable") and r["first"]!=r["second"]),key=lambda r:r["index"])
    assert len(selected)>=4
    cases={}
    jobs=[]
    for row in selected:
        i=row["index"]
        spec=old["cases"][i]
        rp=ROOT/spec["folder"]/"replay.json"
        assert sha(rp)==spec["replay"]
        archive=directory/f"case-{i:02}"
        private=read(archive/"private.json")
        record=read(archive/"decision.json")
        for f in (rp,archive/"private.json",archive/"decision.json"):
            remote[str(f.relative_to(ROOT))]=sha(f)
        first=row["first"]
        second=row["chosen"] if packaged else row["second"]
        assert first!=second
        frames=read(rp)["frames"][:private["ply"]+1]
        parent=ROOT/discovery/f"parent-{i:03}"
        parent.mkdir(exist_ok=False,parents=True)
        prefix=[]
        for j,(prev,nxt) in enumerate(zip(frames,frames[1:])):
            seat=j%2
            prefix.append(dict(move=nxt["move"],elapsed=prev["clocks"][seat]+2.-nxt["clocks"][seat]))
        save(parent/"prefix.json",prefix)
        for side in ("white","black"):
            obs=[frame[side] for frame in frames]
            own={str(j):entry["move"] for j,entry in enumerate(prefix) if j%2==int(side=="black")}
            if side==private["side"]:
                assert obs==private["observations"] and own==private["ownMoves"]
            save(parent/(side+"-private.json"),dict(side=side,observations=obs,ownMoves=own,
                                                    clock=frames[-1]["clocks"][int(side=="black")]))
        for f in parent.iterdir():
            pins[str(f.relative_to(ROOT))]=sha(f)
        game=Path(spec["folder"]).parent.name
        case=dict(index=i,id=parent.name,side=private["side"],ply=private["ply"],actions=[first,second],
                  rootSeconds=record["seconds"] if packaged else record["elapsed"],originGame=game,
                  originSeed=int(game.split("-")[-2]),originOpponent=spec["opponent"],replaySha=spec["replay"])
        board,_,clocks,_=position(dict(discovery=discovery),case)
        from referee import fow_moves
        assert {first,second}.issubset(m.uci() for m in fow_moves(board)) and case["rootSeconds"]<clocks[int(not board.turn)]
        cases[str(i)]=case
        for rep in range(2):
            seed=(117700001 if packaged else 117900001)+16*i+2*rep
            for opponent in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opponent,action=action,seed=seed))
    random.Random(117909001).shuffle(jobs)
    for j,job in enumerate(jobs):
        job["index"]=j
    plan.update(id=identifier,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                output="results/"+identifier,runner="benchmarks/second_opinion/continuations.py",discovery=discovery,
                cases=cases,jobs=jobs,hashes=pins,remoteHashes=remote,diagnosticOnly=not packaged,
                design="All eligible families from the named completed cohort; actions frozen before terminal labels. "
                "One archived hidden board per decision, identical root time, full clocks and private histories. Two "
                "repeat seeds and two frozen opponent policies. Censored branches receive worst possible paired gain. "
                "Never pool opponents. Describe uncertainty by original game. No strength inference or promotion from branch results alone.")
    save(ROOT/"benchmarks/plans"/(identifier+".json"),plan)
    print(identifier,len(jobs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--packaged",action="store_true")
    with compute_slot("verify both private transcripts of every paired branch"):
        register(p.parse_args().packaged)
