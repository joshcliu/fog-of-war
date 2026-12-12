"""Export verified private trajectories from games actually played by the combined policy."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read,save,sha

STUDY="sketch5-apprentice-world-search-2026-11-16-v1"


def extract(folder,game):
    replay=read(folder/"replay.json")
    audit=read(folder/"audit.json")
    score=read(folder/"score.json")
    assert score["game"]==game and not score["failedSide"]
    side="white" if game["white"] else "black"
    rows=[json.loads(s) for s in (folder/"actor.jsonl").open()]
    events=replay["protocol"]["events"]
    views=[e["text"] for e in events if e["side"]==side and e["direction"]=="input" and len(e["text"])==64
           and set(e["text"])<=set("?-PNBRQKpnbrqk")]
    emitted=[e["text"] for e in events if e["side"]==side and e["direction"]=="output"]
    assert emitted==["ready"]+["move "+r["move"] for r in rows]
    tracker=ObservationTracker(game["white"]); turns=[]
    for ply,v in enumerate(views):
        tracker.observe(v)
        if (ply%2==0)!=game["white"]: continue
        r=rows[len(turns)]
        menu=sorted(m.uci() for m in tracker.legal_moves())
        n=r["learnedWorldSearch"];dist=n.get("nativePolicy")
        assert r["ply"]==ply and r["move"] in menu and n["original"] in menu
        if dist is not None:
            assert set(dist)<=set(menu) and all(x>=0 for x in dist.values()) and abs(sum(dist.values())-1.)<1e-4
        choices=n.get("combined",{})
        if n["mode"]=="world-search":
            assert set(choices)==set(n["roll"])==set(n["sampledRisk"])==set(n["nativeValues"])
            assert r["move"]==max(choices,key=choices.get)
        sample=r.get("kingGuard") or {}
        risks=sample.get("counts",{}) if sample.get("completed") else {}
        # Some native scans use additional internal castle keys. Export only the current private menu.
        risks={k:list(risks[k]) for k in menu if k in risks}
        assert all(0<=lost<=nlegal for nlegal,lost in risks.values())
        turns.append(dict(ply=ply,legal=menu,move=r["move"],native=n["original"],source=r["source"],mode=n["mode"],
                          currentWorlds=r["currentWorlds"],nativePolicy=dist,riskCounts=risks,
                          continuationPoints=n.get("roll"),nativeRootUtility=n.get("nativeValues"),
                          combinedPoints=n.get("combined"),clockSeconds=r["inputClockSeconds"]))
        tracker.record_move(chess.Move.from_uci(r["move"]))
    assert len(turns)==len(rows) and audit["changes"]==sum(t["move"]!=t["native"] for t in turns)
    return dict(id=game["id"],seed=game["seed"],side=side,opponent=game["opponent"],views=views,turns=turns,
                terminalPoints=score["points"],replaySha256=sha(folder/"replay.json"))


def examine(episode,replay):
    by_ply={t["ply"]:t for t in episode["turns"]}
    own=episode["side"]=="white"; board=FowBoard()
    counter=Counter();last=None
    frames=replay["frames"]
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        mover=board.turn
        view=observation(board,mover)
        played=chess.Move.from_uci(after["move"])
        if mover==own:
            t=by_ply[ply]
            assert view==episode["views"][ply] and t["move"]==played.uci()
            native=chess.Move.from_uci(t["native"])
            chosen_loss,native_loss=targets(board,[played,native])
            counter["changed"]+=int(played!=native)
            counter["newImmediateLoss"]+=int(chosen_loss and not native_loss)
            counter["avoidedImmediateLoss"]+=int(native_loss and not chosen_loss)
        if ply+2==len(frames):
            legal=fow_moves(board)
            last=dict(ply=ply+1,mover="white" if mover else "black",move=played.uci(),
                      alternativesSafeOnActualBoard=int((targets(board,legal)==0).sum()))
            if mover==own:
                last.update(native=t["native"],nativeAlsoExposes=bool(native_loss),mode=t["mode"],
                            currentWorlds=t["currentWorlds"],sampledRiskCounts=t["riskCounts"].get(t["move"]))
        board.push(played)
    if replay["reason"]=="King capturable":
        king=board.king(mover)
        last["king"]=chess.square_name(king)
        last["attackers"]=[dict(piece=board.piece_at(s).symbol(),square=chess.square_name(s),visible=view[s]!="?")
                           for s in board.attackers(board.turn,king)]
        assert last["attackers"]
    return dict(id=episode["id"],points=episode["terminalPoints"],counter=counter,last=last)


def main(pilots):
    source=ROOT/"results"/STUDY;p=read(source/"protocol.json")
    games=p["games"][:2] if pilots else [g for g in p["games"] if g["model"]=="world-search"]
    if not pilots:
        assert read(source/"review.json")["completed"]==len(p["games"])
    else:
        assert len(read(source/"pilots.json"))==2
    out=ROOT/"results"/("local-world-search-experience-2026-11-16-v1"+("-pilots" if pilots else ""))
    out.mkdir(exist_ok=False)
    episodes=[extract(source/g["id"]/"game",g) for g in games]
    archive=out/"private-trajectories.jsonl.gz"
    with archive.open("xb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as dest:
        for e in episodes:
            dest.write((json.dumps(e,separators=(",",":"),allow_nan=False)+"\n").encode())
    # Join to the true position for interpretation only after all private action records are frozen.
    notes=[examine(e,read(source/e["id"]/"game/replay.json")) for e in episodes]
    save(out/"game-review.json",notes)
    turns=[t for e in episodes for t in e["turns"]]
    counters=sum((Counter(n["counter"]) for n in notes),Counter())
    summary=dict(games=len(episodes),turns=len(turns),returnedNativePolicies=sum(t["nativePolicy"] is not None for t in turns),
                 searchComparisons=sum(t["combinedPoints"] is not None for t in turns),uniqueSeeds=len({e["seed"] for e in episodes}),
                 modes=Counter(t["mode"] for t in turns),pairedImmediateEffects=counters,archiveSha256=sha(archive),
                 studyProtocolSha256=sha(source/"protocol.json"),developmentOnly=True)
    save(out/"review.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--pilots",action="store_true");args=ap.parse_args()
    with compute_slot("freeze on-policy learner/search experience and audit action outcomes"):
        main(args.pilots)
