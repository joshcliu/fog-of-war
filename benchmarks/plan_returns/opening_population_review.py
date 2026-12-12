"""Audit the registered opening policy and compare its matched games by color and defender."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import statistics

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,observation,fow_moves,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.private_opening import OpeningHistory

STUDY=ROOT/"results/sketch5-elite-opening-games-2026-11-16-v1"
DEST=ROOT/"results/local-elite-opening-game-review-2026-11-16-v1"


def review_game(cfg,g,table):
    folder=STUDY/g["id"]/"game"
    recorded=read(folder/"score.json")
    assert recorded["game"]==g and not recorded["failedSide"]
    replay=read(folder/"replay.json")
    meta=read(folder/"audit.json")
    frames=replay["frames"];side="white" if g["white"] else "black"
    actor=[json.loads(line) for line in (folder/"actor.jsonl").open()]
    observer=OpeningHistory(g["white"])
    board=FowBoard();rep=Counter({position_key(board):1})
    clocks=[cfg["base"]]*2
    interventions=[]
    sources=Counter()
    for i,(before,after) in enumerate(zip(frames,frames[1:])):
        assert outcome(board,rep) is None and before["clocks"]==clocks
        for col in ("white","black"):
            assert before[col]==observation(board,col=="white")
        observer.observe(before[side])
        mover=int(not board.turn);own=board.turn==g["white"]
        move=board.parse_uci(after["move"]);assert move in fow_moves(board)
        elapsed=clocks[mover]+cfg["increment"]-after["clocks"][mover]
        assert -.000002<=elapsed<clocks[mover] and after["clocks"][1-mover]==clocks[1-mover]
        if own:
            r=actor[i//2]
            assert r["move"]==move.uci() and r["arenaLogging"]["droppedRecords"]==0
            sources[r["source"]]+=1
            if g["model"]=="opening" and i<16:
                book=r["privateOpening"]
                assert book["key"]==observer.key()
                assert book["proposed"]==table.get(observer.key(),{}).get("move")
                assert book["applied"]==(book["original"]!=move.uci())
                if book["applied"]:
                    assert book["proposed"]==move.uci() and not (r.get("kingGuard") or {}).get("changed")
                    interventions.append(dict(ply=i,original=book["original"],played=after["move"],private=before[side],key=book["key"]))
            else:
                assert "privateOpening" not in r
            observer.own_move(move.uci())
        board.push(move);rep[position_key(board)]+=1;clocks=after["clocks"]
    result,reason=outcome(board,rep)
    assert (result,reason)==(replay["result"],replay["reason"]) and reason==recorded["reason"]
    assert meta["changes"]==len(interventions) and meta["plies"]==len(frames)-1
    points=.5 if result=="1/2-1/2" else float((result=="1-0")==g["white"])
    assert points==recorded["points"]
    return dict(id=g["id"],side=side,opponent=g["opponent"],arm=g["model"],pair=g["pair"],points=points,
                reason=reason,plies=len(frames)-1,changes=interventions,sources=sources,
                moves=[f["move"] for f in frames[1:]],ownClockEnd=clocks[int(not g["white"])])


def study():
    p=read(STUDY/"protocol.json");claimed=read(STUDY/"review.json")
    assert sha(ROOT/p["table"])==p["hashes"][p["table"]]
    table=read(ROOT/p["table"]);records=[]
    for g in p["games"]:
        r=review_game(p["clocks"][g["stage"]],g,table)
        if g["stage"]=="screen":
            records.append(r)
    assert len(records)==144 and len({r["id"] for r in records})==144
    groups=defaultdict(lambda:defaultdict(list));twins=defaultdict(dict)
    for r in records:
        groups[r["opponent"]][r["arm"]].append(r)
        twins[r["opponent"],r["side"],r["pair"]][r["arm"]]=r
    scores={};substitutions=Counter();pairs=[]
    for opp,arms in groups.items():
        scores[opp]={}
        for arm,rows in arms.items():
            def cell(rs):
                vals=[r["points"] for r in rs]
                return dict(games=len(rs),points=sum(vals),W=vals.count(1.),D=vals.count(.5),L=vals.count(0.))
            scores[opp][arm]=dict(overall=cell(rows),white=cell([r for r in rows if r["side"]=="white"]),
                                  black=cell([r for r in rows if r["side"]=="black"]))
            assert sum(r["points"] for r in rows)==claimed["scores"][opp]["points"][arm]
    for (opp,side,pair),arms in twins.items():
        candidate,reference=arms["opening"],arms["native"]
        n=next((i for i,(a,b) in enumerate(zip(candidate["moves"],reference["moves"])) if a!=b),
               min(len(candidate["moves"]),len(reference["moves"])))
        changes=candidate["changes"]
        for change in changes:substitutions[change["original"]+" to "+change["played"]]+=1
        pairs.append(dict(opponent=opp,side=side,pair=pair,opening=candidate["id"],native=reference["id"],
                firstDivergence=n,candidateChanges=len(changes),changedAtFirstDivergence=any(c["ply"]==n for c in changes),
                delta=candidate["points"]-reference["points"],openingPoints=candidate["points"]))
    assert len(pairs)==72
    examples={}
    for kind in (-1,1):
        eligible=[r for r in pairs if r["delta"]==kind and r["changedAtFirstDivergence"]]
        eligible.sort(key=lambda x:(x["firstDivergence"],x["opening"]))
        if eligible:
            examples[str(kind)]=eligible[len(eligible)//2]
    stats=dict(safety=read(STUDY/"safety.json"),scores=scores,paired=claimed["scores"],passed=claimed["passed"],
        completed=144,plies=sum(x["plies"] for x in records),forfeits=0,
        interventions=sum(substitutions.values()),substitutions=substitutions,
        gamesWithSubstitutions=sum(bool(r["candidateChanges"]) for r in pairs),
        firstDivergenceChangedByBook=sum(r["changedAtFirstDivergence"] for r in pairs),
        medianCandidateSecondsLeft=statistics.median(x["ownClockEnd"] for x in records if x["arm"]=="opening"),
        examples=examples)
    DEST.mkdir(exist_ok=False);save(DEST/"pairs.json",pairs);save(DEST/"games.json",records);save(DEST/"review.json",stats)
    print(json.dumps({k:stats[k] for k in ("scores","interventions","gamesWithSubstitutions","firstDivergenceChangedByBook","passed")}))


if __name__=="__main__":
    with compute_slot("independent review of the elite private openings"):study()
