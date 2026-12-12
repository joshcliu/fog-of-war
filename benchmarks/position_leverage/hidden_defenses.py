"""Can two privately chosen moves force incompatible king defenses in the same opponent view?"""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from math import isfinite
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.king_information.policy import native_pair
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha


def hidden_gain(first, second):
    """For equal randomization, compare a shared best defense to an informed one."""
    if first & second:
        return 0.
    return .5 if first and second else 0.


def offers(row):
    if not native_pair(row):
        return []
    guard=row["kingGuard"]
    values=guard["values"]
    native=row["move"]
    alts=[m for m,v in values.items() if m!=native and isfinite(v)
          and v>=values[native]-.10 and guard["counts"].get(m)==[guard["worlds"],0]]
    return [native,*sorted(alts,key=lambda m:(-values[m],m))[:3]]


def examine(fen, view, legal, moves, evidence=False):
    b=FowBoard(fen)
    actor=b.turn
    original_king=b.king(actor)
    if original_king is None or observation(b,actor)!=view or {m.uci() for m in fow_moves(b)}!=set(legal):
        raise ValueError("Root disagrees with decision inputs")
    actions={}
    for name in moves:
        b.push_uci(name)
        opp=b.turn
        if b.king(opp) is not None and not b.is_attacked_by(opp,b.king(actor)):
            key=observation(b,opp)
            actions[name]=(b.copy(stack=False),key,b.is_attacked_by(actor,b.king(opp)))
        b.pop()
    out={}
    defense_cache={}
    for a,c in combinations(moves,2):
        k=(a,c)
        if a not in actions or c not in actions:
            continue
        first,x,threat1=actions[a]
        second,y,threat2=actions[c]
        if x!=y:
            out[k]=dict(hidden=False)
            continue
        arms=[]
        for move,board in [(a,first),(c,second)]:
            if move not in defense_cache:
                replies=fow_moves(board)
                safe=set()
                for r in replies:
                    board.push(r)
                    if board.king(actor) is None or not board.is_attacked_by(actor,board.king(not actor)):
                        safe.add(r.uci())
                    board.pop()
                defense_cache[move]=({r.uci() for r in replies},safe)
            arms.append(defense_cache[move])
        if arms[0][0]!=arms[1][0] or not arms[0][0]:
            # Different legal menus distinguish the actions even when the 64 squares match.
            out[k]=dict(hidden=False)
            continue
        s,t=arms[0][1],arms[1][1]
        out[k]=dict(hidden=True,bothThreats=threat1 and threat2,individual=bool(s and t),
                    common=len(s&t),gain=hidden_gain(s,t))
        if evidence and out[k]["gain"]:
            out[k]["safeReplies"]=[sorted(s),sorted(t)]
    return out


def evaluate(roster,spec):
    folder=ROOT/roster["output"]/spec["id"]/"game"
    assert read(folder/"audit.json")["passed"]
    recs={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    frames=read(folder/"replay.json")["frames"]
    side=spec["color"]
    actor=Stream(side)
    counts=Counter()
    for f in frames[:-1]:
        t=f["ply"]; view=f[side]
        info=actor.observe(view,f["clocks"][int(side=="black")])
        if info is None:
            continue
        row=recs[t]
        actor.record(row["move"])
        moves=offers(row)
        if len(moves)<2 or not row.get("roots"):
            continue
        roots=sorted(set(row["roots"]),key=lambda s:sha256(("mixed-king-defense-v1|"+s).encode()).digest())
        if len(roots)<4 or len(roots)>32 or len({position_key(FowBoard(r)) for r in roots})!=len(roots):
            continue
        counts["privateDecisions"]+=1
        reports=[examine(fen,view,info["legal"],moves) for fen in roots[:4]]
        promising=set()
        for report in reports:
            for pair,metric in report.items():
                counts["eligibleWorldPairs"]+=1
                if metric["hidden"]:
                    counts["hiddenWorldPairs"]+=1
                    counts["bothAttack"]+=metric["bothThreats"]
                    counts["individuallyDefensible"]+=metric["individual"]
                    counts["disjointWorldPairs"]+=metric["gain"]>0
                    if metric["gain"]:
                        promising.add(pair)
        if not promising:
            continue
        reports.extend(examine(fen,view,info["legal"],moves) for fen in roots[4:])
        for a,c in sorted(promising):
            wins=sum(r.get((a,c),{}).get("gain",0)>0 for r in reports)
            if 4*wins>=len(roots):
                return dict(game=spec["id"],side=side,ply=t,actions=[a,c],view=view,legal=info["legal"],
                            supported= wins,worlds=len(roots),family=[spec["opponent"],spec["seed"]]),counts
    return None,counts


def label(roster,p):
    frames=read(ROOT/roster["output"]/p["game"]/"game/replay.json")["frames"]
    from referee import outcome
    board=FowBoard()
    historical=Counter([position_key(board)])
    for frame in frames[1:p["ply"]+1]:
        board.push_uci(frame["move"])
        historical[position_key(board)]+=1
    metric=examine(board.fen(en_passant="fen"),p["view"],p["legal"],p["actions"],True).get(tuple(p["actions"]),{})
    # If either first action draws immediately the defender does not get a reply.
    terminals=[]
    for move in p["actions"]:
        board.push_uci(move)
        reps=historical.copy()
        reps[position_key(board)]+=1
        terminals.append(outcome(board,reps))
        board.pop()
    return dict(game=p["game"],ply=p["ply"],actions=p["actions"],actual=metric,terminal=terminals,
                valid=not any(terminals) and metric.get("gain",0)>0)


def main(path):
    p=read(path)
    for f,h in p["pins"].items():
        assert sha(ROOT/f)==h,f
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    assert hidden_gain({"a"},{"b"})==.5 and hidden_gain({"a","b"},{"b","c"})==0
    assert hidden_gain(set(),{"a"})==0 and hidden_gain(set(),set())==0
    sources=[read(ROOT/f) for f in p["sources"]]
    totals={};sealed={}
    for cohort in sources:
        counts=Counter()
        choices=[]
        for game in cohort["games"]:
            if game["stage"]!="population":
                continue
            pick,work=evaluate(cohort,game)
            counts.update(work)
            counts["games"]+=1
            if pick:
                choices.append(pick)
        sealed[cohort["id"]]=choices
        totals[cohort["id"]]=dict(counts)
    save(out/"private.json",sealed)
    actual={}
    for cohort in sources:
        key=cohort["id"]
        choices=sealed[key]
        actual[key]=[label(cohort,c) for c in choices]
        families={tuple(c["family"]) for c in choices}
        hits=sum(r["valid"] for r in actual[key])
        totals[key].update(choices=len(choices),families=len(families),actualHits=hits,
                           passed=len(families)>=4 and hits>=1)
    result=dict(byCohort=totals,passed=all(v["passed"] for v in totals.values()))
    save(out/"factual.json",actual)
    save(out/"result.json",result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    with compute_slot("test mixed attacks that require incompatible private defenses"):
        main(Path(sys.argv[1]))
