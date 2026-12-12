"""Check actual private streams, packed inputs and both trained actors on the MIT wire."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from referee import run_match
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.submission_composition.study import read,save,sha
from research.search_apprentice import ApprenticeSeat

PLAN=ROOT/"benchmarks/plans/private-search-apprentice-2026-11-16-v1.json"


def certify():
    p=read(PLAN);data=ROOT/p["dataOutput"];fit=ROOT/p["fitOutput"]
    out=ROOT/"results/local-search-apprentice-wire-2026-11-16-v1";out.mkdir(exist_ok=False)
    hashes=read(fit/"review.json")["checkpointHashes"]
    arms=list(hashes)
    for arm,h in hashes.items():assert sha(fit/(arm+".pt"))==h
    records=read(data/"sources.json")["test"]
    torch.set_num_threads(1)
    checked=0
    with np.load(data/"test.npz",allow_pickle=False) as src:
        packed={k:src[k] for k in src.files}
    offsets=np.r_[0,np.cumsum(packed["length"])]
    for i in range(3):
        folder=ROOT/records[i]["path"]
        for side in ("white","black"):
            private=read(folder/(side+"-private.json"))
            acting=[(int(k),v) for k,v in private["decisions"].items() if v["teacher"]]
            if not acting: continue
            by_ply={int(packed["ply"][j]):j for j in np.where(packed["game"]==i)[0]}
            for arm in arms:
                seat=ApprenticeSeat(side=="white",fit/(arm+".pt"))
                for ply,obs in enumerate(private["observations"]):
                    seat.history.observe(obs)
                    if str(ply) not in private["ownMoves"]:continue
                    played=chess.Move.from_uci(private["ownMoves"][str(ply)])
                    menu=sorted(seat.history.tracker.legal_moves(),key=lambda m:m.uci())
                    assert played in menu
                    j=by_ply[ply]
                    tokens,context,actions=seat.history.encode(menu)
                    assert np.array_equal(tokens,packed["tokens"][j]) and np.array_equal(context*64,packed["context"][j])
                    assert np.array_equal(actions,packed["actions"][offsets[j]:offsets[j+1]])
                    m,row=seat.choose();assert m in menu and row["legal"]==len(menu)
                    seat.history.record_move(played);checked+=1
    proofs=[]
    for i in range(2):
        folder=out/f"wire-{i}";folder.mkdir()
        commands=[]
        for index,side in enumerate(("white","black")):
            arm=arms[(i+index)%2]
            commands.append([sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/apprentice_actor.py"),
                             "--model",str(fit/(arm+".pt")),"--metrics",str(folder/(side+".jsonl"))])
        replay=run_match(*commands,base=30.,increment=1.,max_plies=512,match_id=f"apprentice-wire-{i}")
        save(folder/"replay.json",replay)
        assert not replay.get("failedSide") and not replay["warnings"]
        replay_truth(replay,dict(base=30.,increment=1.,maxPlies=512))
        audit_startup(replay)
        frames=replay["frames"]
        for idx,side in enumerate(("white","black")):
            linear=ApprenticeSeat(side=="white",fit/(arms[(i+idx)%2]+".pt"))
            log=[json.loads(s) for s in (folder/(side+".jsonl")).read_text().splitlines()]
            used=0
            for ply,(a,b) in enumerate(zip(frames,frames[1:])):
                linear.history.observe(a[side])
                if ply%2==idx:
                    move,_=linear.choose()
                    assert move.uci()==b["move"]==log[used]["move"]
                    linear.history.record_move(move);used+=1
            assert len(log)==used
        proofs.append(dict(plies=len(frames)-1,reason=replay["reason"],result=replay["result"]))
    save(out/"qualification.json",dict(weights=hashes,privatePackedDecisions=checked,wireGames=proofs,passed=True))
    print("Private decisions",checked,"wire outcomes",proofs)


if __name__=="__main__":
    with compute_slot("CPU release-wire and transcript audit of two frozen apprentices"):
        certify()
