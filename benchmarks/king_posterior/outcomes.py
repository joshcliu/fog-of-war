"""Validate every paired game and independently examine location and king-safety evidence."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup
from benchmarks.king_posterior.build import ARCHIVE, FORECAST, RATES
from benchmarks.king_posterior.runtime import Instrument
from benchmarks.king_posterior.study import activation, summarize
from benchmarks.live_belief.study import audited_result
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha


def locations(board, view, row, reader, white):
    if not row["roots"] or reader.reader.tracker.enemy in view:
        return None
    roots = [FowBoard(fen) for fen in row["roots"]]
    if any(root.turn!=white or observation(root,white)!=view for root in roots):
        raise ValueError("Logged search roots disagree with the player's observation")
    locs = [r.king(not white) for r in roots]
    policy = reader.roots(roots,white)
    if policy is None:
        weights=[1.] * len(roots)
    else:
        weights=policy.weights
    weighted,raw=Counter(),Counter()
    action=chess.Move.from_uci(row["move"])
    compatible=all(action in r.generate_pseudo_legal_moves(chess.BB_SQUARES[action.from_square],
                       chess.BB_SQUARES[action.to_square]) for r in roots)
    raw_threat=[0.,0.]
    weighted_threat=[0.,0.]
    def threats_after(source):
        source.push(action)
        try:
            own,enemy=source.king(white),source.king(not white)
            return (own is None or source.is_attacked_by(not white,own),
                    enemy is None or source.is_attacked_by(white,enemy))
        finally:
            source.pop()
    for root,square,w in zip(roots,locs,weights,strict=True):
        weighted[square]+=float(w)/len(roots)
        raw[square]+=1./len(roots)
        for k,flag in enumerate(threats_after(root) if compatible else ()):
            if flag:
                raw_threat[k]+=1./len(roots)
                weighted_threat[k]+=float(w)/len(roots)
    actual=board.king(not white)
    # Outcomes enter only here, after the forecast was computed from the public wire.
    def error(dist):
        return 1 + sum(p*p for p in dist.values()) - 2*dist[actual]
    largest=max(abs(weighted[s]-raw[s]) for s in raw)
    assert action in board.generate_pseudo_legal_moves()
    truth=threats_after(board)
    tactical={name:dict(raw=raw_threat[k],posterior=weighted_threat[k],actual=truth[k])
              for k,name in enumerate(("ownKingExposed","attackOnEnemyKing"))} if compatible else {}
    return dict(ply=row["ply"], n=len(roots), actual=chess.square_name(actual), rawTruth=raw[actual],tactical=tactical,
                posteriorTruth=weighted[actual], shift=largest, predicted=chess.square_name(max(weighted,key=weighted.get)),
                rawLoss=error(raw), posteriorLoss=error(weighted))


def trajectory(replay,rows,side,score,model,rates):
    white=side=="white"
    reader=Instrument(white,model,rates)
    byply={r["ply"]:r for r in rows}
    b=FowBoard()
    scored=[]
    last=None
    private_plies=set()
    events=[e for e in replay["protocol"]["events"] if e["direction"]=="input" and e["side"]==side and len(e["text"])==64]
    for event in events:
        ply=event["ply"]
        assert ply==len(private_plies)
        private_plies.add(ply)
        if ply: b.push_uci(replay["frames"][ply]["move"])
        view=event["text"]
        reader.begin()
        reader.observe(view)
        if ply not in byply:
            continue
        row=byply[ply]
        assert observation(b,white)==view
        loc=locations(b,view,row,reader,white)
        if loc is not None:
            scored.append(loc)
        if row is rows[-1]:
            g=row.get("kingGuard") or {}
            counts=g.get("counts") or {}
            action=counts.get(row["move"])
            values={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9}
            material=sum(v*(len(b.pieces(k,white))-len(b.pieces(k,not white))) for k,v in values.items())
            last=dict(ply=ply,move=row["move"],source=row["source"],worlds=row["currentWorlds"],roots=len(row["roots"]),
                      guardCount=action, guardAlternatives=counts, materialLead=material,
                      underAttack=b.is_attacked_by(not white,b.king(white)), location=loc,
                      privateView=view,moveWeightedPasses=(row.get("kingPosterior") or {}).get("weightedPasses"))
    assert set(byply)<=private_plies and last is not None
    eligible=[r for r in scored if r["tactical"]]
    tactical={name:{arm:mean((r["tactical"][name][arm]-r["tactical"][name]["actual"])**2 for r in eligible)
                    for arm in ("raw","posterior")} for name in ("ownKingExposed","attackOnEnemyKing")} if eligible else {}
    return dict(scored=len(scored),missing=sum(r["rawTruth"]==0 for r in scored),tacticalTurns=len(eligible),tacticalBrier=tactical,
                rawBrier=mean(r["rawLoss"] for r in scored) if scored else None,
                learnedBrier=mean(r["posteriorLoss"] for r in scored) if scored else None,
                largestShift=max(scored,key=lambda x:x["shift"]) if scored else None,
                lastDecision=last)


def matched_openings(output,plan):
    """Find the first different move with the same opening in both historical-opponent games."""
    specs={(s["arm"],s["opponent"],s["seed"],s["color"]):s for s in plan["games"] if s["stage"]=="population"}
    out=[]
    for (arm,op,seed,side),s in specs.items():
        if arm!="release":continue
        runs={}
        for label in ("posterior","release"):
            config=specs[label,op,seed,side]
            folder=output/label/config["id"]/"game"
            frames=read(folder/"replay.json")["frames"]
            byply={r["ply"]:r for r in metrics(folder/"candidate.jsonl")}
            runs[label]=(frames,byply,read(folder/"summary.json")["score"])
        new,traces,points=runs["posterior"]
        old,original,control=runs["release"]
        case=dict(opponent=op,seed=seed,color=side,candidate=points,control=control,
                  weightedCommonDecisions=0,firstChangedBy=None)
        for i in range(1,min(len(new),len(old))):
            ply=i-1
            assert new[ply][side]==old[ply][side]
            mine=(ply%2==0)==(side=="white")
            if mine:
                row=traces[ply]
                weighted=row["kingPosterior"]["weightedPasses"]>0
                case["weightedCommonDecisions"]+=int(weighted)
            if new[i]["move"]==old[i]["move"]:continue
            case.update(firstChangedBy="candidate" if mine else "opponent",ply=ply,
                        played=new[i]["move"],other=old[i]["move"])
            if mine:
                ref=original[ply]
                case.update(actualWeightedPass=weighted,sameEndpointDigest=row["digest"]==ref["digest"],
                            sameRootDraw=Counter(row["roots"])==Counter(ref["roots"]),
                            source=row["source"],controlSource=ref["source"],
                            guardOverrode=(row.get("kingGuard") or {}).get("changed",False))
            break
        out.append(case)
    assert len(out)==48
    return out


def audit(path):
    plan=read(path)
    output=ROOT/plan["output"]
    official=read(output/"review.json")
    receipt=read(output/"qualification.json")
    assert read(output/"protocol.json")==plan and receipt["wire"]["parent"]==receipt["wire"]["off"]==receipt["wire"]["on"]
    assert receipt["archive"]==official["archive"]==plan["expectedArchive"]==sha(ROOT/"dist"/ARCHIVE)==sha(output/ARCHIVE)
    pins=read(output/"pins.json")
    assert all(pins[k]==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    for k,v in pins.items():
        if (ROOT/k).is_file(): assert sha(ROOT/k)==v,k
    roster=read(output/"roster.json")["bots"]
    model,rates=read(ROOT/FORECAST/"model.json"),read(ROOT/RATES)["rates"]
    rows=[]
    cells=defaultdict(Counter)
    scores=defaultdict(dict)
    records=[]
    for spec in plan["games"]:
        arm,op,side,stage=[spec[k] for k in ("arm","opponent","color","stage")]
        folder=output/arm/spec["id"]/"game"
        summary=read(folder/"summary.json")
        replay=read(folder/"replay.json")
        assert spec==read(folder/"spec.json") and all(summary[k]==v for k,v in spec.items())
        assert summary["failure"] is None and replay[side]==read(folder/"candidate.launch.json")["candidate"]==plan["labels"][arm]
        groups=[metrics(folder/(role+".jsonl")) for role in ("candidate","opponent")]
        proof=audited_result(replay,groups,summary,[roster["candidate"],roster[op]],plan["clocks"][stage])
        old=read(folder/"audit.json")
        assert old["passed"] and old["retainedDeadlineEvents"]==proof["retainedDeadlineEvents"]
        tallies=activation(groups[0],arm)
        assert tallies==read(folder/"activation.json")
        other="black" if side=="white" else "white"
        assert replay[other]==roster[op]["label"]
        if op=="frozen":
            assert replay[other]==read(folder/"opponent.launch.json")["candidate"]==plan["labels"]["release"]
            activation(groups[1],"release")
        cell=cells[f"{stage}/{arm}/{op}"]
        cell.update(tallies)
        cell.update(games=1,points=summary["score"])
        cell[{1:"wins",0:"losses",.5:"draws"}[summary["score"]]]+=1
        if stage=="population":
            scores[arm,op][(spec["seed"],side)]=summary["score"]
            trace=trajectory(replay,groups[0],side,summary["score"],model,rates)
            records.append(dict(id=spec["id"],folder=str(folder.relative_to(ROOT)),arm=arm,opponent=op,
                                score=summary["score"],color=side,reason=summary["reason"],**trace))
        rows.append(summary)
    starts=startup(sorted(output.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert starts["initializations"]==2*len(rows)==256
    verified=summarize(plan,rows)
    assert all(official[k]==v for k,v in verified.items()) and official["games"]==len(rows) and official["failures"]==0
    intervals={}
    for (arm,op),pairs in scores.items():
        if arm!="posterior": continue
        seeds={s for s,_ in pairs}
        intervals[op]=interval({s:(pairs[s,"white"]+pairs[s,"black"])/2 for s in seeds})
        if ("release",op) in scores:
            ctl=scores["release",op]
            intervals[op]["vsRelease"]=interval({s:sum(pairs[s,c]-ctl[s,c] for c in ("white","black"))/2 for s in seeds})
    result=dict(rows=records,cells=cells,intervals=intervals,matchedOpenings=matched_openings(output,plan),
                starts=starts["initializations"],verified=verified,
                checkpoint=receipt["archive"],failures=0)
    target=output/"independent-game-review.json"
    if target.exists(): assert read(target)==result
    else: save(target,result)
    print(json.dumps(dict(summary=verified,starts=starts["initializations"],intervals=intervals)))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    with compute_slot("independent frozen checkpoint and game replay audit"):
        audit(parser.parse_args().plan)
