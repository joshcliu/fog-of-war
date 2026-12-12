"""Score matched whole games and locate final king threats from the acting player's private roots."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_goal_roster.match import closed_audit
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.submission_composition.study import read,sha,save


def danger(board,m,seat):
    board.push(m)
    try:
        king=board.king(seat)
        return bool(board.king(not seat) is not None and (king is None or board.is_attacked_by(not seat,king)))
    finally:board.pop()


def material(b,seat):
    values=(1,3,3,5,9)
    return sum(v*(len(b.pieces(i,seat))-len(b.pieces(i,not seat))) for i,v in enumerate(values,1))


def final_decision(spec,frames,last):
    seat=spec["color"]=="white"
    b=FowBoard()
    for f in frames[1:last["ply"]+1]:b.push_uci(f["move"])
    action=chess.Move.from_uci(last["move"])
    assert b.turn==seat and frames[-1]["move"]==last["move"] and last["ply"]==len(frames)-2
    menu=sorted(fow_moves(b),key=lambda m:m.uci())
    assert action in menu and danger(b,action,seat)
    view=observation(b,seat)
    assert view==frames[last["ply"]][spec["color"]]
    safes=[m for m in menu if not danger(b,m,seat)]
    balance=material(b,seat)
    king=b.king(seat)
    b.push(action)
    destination=b.king(seat)
    attackers=[]
    for square in b.attackers(not seat,destination):
        symbol=b.piece_at(square).symbol()
        history=[f["ply"] for f in frames[:last["ply"]+1] if f[spec["color"]][square]==symbol]
        attackers.append(dict(square=chess.square_name(square),piece=symbol,visibleBefore=view[square]!="?",
                              lastSeenSameTypeOnSquare=max(history,default=None)))
    b.pop()
    frequencies=Counter(last["roots"]);valid=0;invalid=0;exposed=Counter();placements=0
    for fen,n in frequencies.items():
        world=FowBoard(fen)
        if world.turn!=seat or observation(world,seat)!=view or set(fow_moves(world))!=set(menu):
            invalid+=n
            continue
        valid+=n;placements+=int(world.board_fen()==b.board_fen())*n
        for m in menu:exposed[m]+=int(danger(world,m,seat))*n
    safest=min((exposed[m] for m in menu),default=0)
    least=[m.uci() for m in menu if valid and exposed[m]==safest]
    return dict(id=spec["id"],seed=spec["seed"],color=spec["color"],ply=last["ply"],move=last["move"],king=chess.square_name(king),
                materialLeadBefore=balance,safeAlternatives=[m.uci() for m in safes],source=last["source"],
                worlds=last["currentWorlds"],sampled=len(last["roots"]),compatibleDraws=valid,incompatibleDraws=invalid,
                truthPlacementDraws=placements,playedDangerDraws=exposed[action],minimumDangerDraws=safest,lowestRiskMoves=least,
                lowestRiskActuallySafe=sorted(set(least)&{m.uci() for m in safes}),attackers=attackers,privateView=view)


def review(plan_path):
    p=read(plan_path);root=ROOT/p["output"];remote=read(root/"review.json")
    assert read(root/"protocol.json")==p
    pins=read(root/"frozen-inputs.json")
    assert all(pins[k]==v for k,v in {**p["hashes"],**p["remoteHashes"]}.items())
    local={k:v for k,v in pins.items() if (ROOT/k).is_file()}
    for name,digest in local.items():assert sha(ROOT/name)==digest,name
    roster=read(ROOT/p["rosterPlan"])
    games={};losses=defaultdict(list);summary=defaultdict(Counter);sources=defaultdict(Counter);traces={}
    for spec in p["games"]:
        arm,op,stage=spec["arm"],spec["opponent"],spec["stage"]
        folder=root/arm/spec["id"]/"game"
        streams=[[json.loads(s) for s in (folder/(side+".jsonl")).read_text().splitlines()] for side in ("candidate","opponent")]
        replay=read(folder/"replay.json");res=read(folder/"summary.json")
        assert all(res[k]==v for k,v in spec.items()) and read(folder/"audit.json")["passed"]
        closed_audit(replay,streams,res,[roster["bots"]["candidate"],roster["bots"][op]],p["clocks"][stage])
        assert read(folder/"candidate.launch.json")["candidate"]==replay[spec["color"]]
        if stage!="population":continue
        key=(arm,op);ident=(spec["seed"],spec["color"])
        rows=streams[0];frames=replay["frames"];total=summary[key]
        games[(arm,op,*ident)]=res["score"]
        traces[(arm,op,*ident)]=([f["move"] for f in frames[1:]],{r["ply"]:r for r in rows})
        total.update(dict(games=1,points=res["score"],decisions=len(rows),plies=res["plies"]))
        for r in rows:
            sources[key][r["source"]]+=1
            total["decSeconds"]+=r["decisionSeconds"]
            total["empty"]+=r["currentWorlds"]==0
            total["iterations"]+=r["iterations"] or 0
            if r["source"] in ("search","search_checkpoint"):
                total["searchDecisions"]+=1;total["searchSeconds"]+=r["decisionSeconds"]
            for k,v in r.get("learnedLeaves",{}).items():total[k]+=v
        if res["score"]==0 and res["reason"]=="King capturable":
            losses[key].append(final_decision(spec,frames,rows[-1]))
    startup=startup_audit(sorted(root.glob("*/*/game/startup-admission.jsonl")),p["resources"]["startupSlots"])
    assert startup["initializations"]==2*len(p["games"])
    arm_stats={};paired={};divergences=[]
    for (arm,op),t in summary.items():
        assert t["points"]==remote["pointsOutOf24"][op][arm] and t["games"]==24
        failing=losses[arm,op]
        arm_stats[arm+"/"+op]=dict(totals=dict(t),sources=dict(sources[arm,op]),lastMoves=dict(
            losses=len(failing),upMaterial=sum(r["materialLeadBefore"]>0 for r in failing),
            couldAvoid=sum(bool(r["safeAlternatives"]) for r in failing),
            zeroPrivateRoots=sum(r["compatibleDraws"]==0 for r in failing),
            missesDanger=sum(r["compatibleDraws"]>0 and r["playedDangerDraws"]==0 for r in failing),
            saferKnownAlternative=sum(r["minimumDangerDraws"]<r["playedDangerDraws"] and bool(r["lowestRiskActuallySafe"]) for r in failing)))
    for op in p["opponents"]:
        seeds=sorted({s for a,o,s,c in games if o==op})
        assert len(seeds)==12
        diffs=[];at_same_prefix=[]
        for s in seeds:
            diffs.append(sum(games["learned",op,s,c]-games["release",op,s,c] for c in ("white","black"))/2)
            for c in ("white","black"):
                ma,ra=traces["release",op,s,c];mb,rb=traces["learned",op,s,c]
                end=next((i for i,(a,b) in enumerate(zip(ma,mb)) if a!=b),min(len(ma),len(mb)))
                if end<min(len(ma),len(mb)):
                    candidate=end%2==int(c=="black")
                    item=dict(opponent=op,seed=s,color=c,ply=end,player="candidate" if candidate else "opponent",
                              prefix=ma[:end],releaseMove=ma[end],learnedMove=mb[end],
                              releaseScore=games["release",op,s,c],learnedScore=games["learned",op,s,c])
                    if candidate:
                        assert ra[end]["move"]==ma[end] and rb[end]["move"]==mb[end]
                        item["releaseIterations"]=ra[end]["iterations"]
                        item["learnedIterations"]=rb[end]["iterations"]
                        item["learnedChangedLeaves"]=rb[end]["learnedLeaves"]["changedChildren"]
                    divergences.append(item)
                ratios=[]
                for ply in sorted(ra.keys()&rb.keys()):
                    if ply>end:break
                    a,b=ra[ply],rb[ply]
                    if a["source"]=="search" and b["source"]=="search" and min(a["iterations"] or 0,b["iterations"] or 0)>0:
                        ratios.append((b["iterations"]/b["decisionSeconds"])/(a["iterations"]/a["decisionSeconds"]))
                if ratios:at_same_prefix.append(float(np.median(ratios)))
        d=np.array(diffs);rng=np.random.default_rng(11626)
        interval=np.quantile(d[rng.integers(len(d),size=(10000,len(d)))].mean(axis=1),[.025,.975])
        paired[op]=dict(pointRateDifference=float(d.mean()),paired95=interval.tolist(),comparableGames=len(at_same_prefix),
                        medianPerGameIterationRateRatio=float(np.median(at_same_prefix)) if at_same_prefix else None)
    record=dict(games=len(p["games"]),localHashes=len(local),remoteHashes=len(pins),strength=remote,startups=startup["initializations"],
                paired=paired,arms=arm_stats,matchedGameDivergences=divergences,
                terminalKingLosses={"/".join(k):v for k,v in losses.items()},
                protocol=sha(plan_path),script=sha(Path(__file__)))
    dest=root/"independent-review.json"
    if dest.exists():assert read(dest)==record
    else:save(dest,record)
    print(json.dumps(dict(paired=paired,score=remote["pointsOutOf24"],arms={k:v["lastMoves"] for k,v in arm_stats.items()})))


if __name__=="__main__":
    with compute_slot("independent closed learned-search matches and visibility review"):
        review(Path(sys.argv[1]).resolve())
