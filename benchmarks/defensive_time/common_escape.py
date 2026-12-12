"""Can one legal defense cover the hidden threats that look identical to our bot?"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def combine(events):
    """Probability of immediate survival for a best response per private observation."""
    groups = defaultdict(list)
    for key, moves, mass in events:
        groups[key].append((moves,mass))
    private = oracle = 0.
    ambiguous = 0
    for items in groups.values():
        totals = defaultdict(float)
        for safe, mass in items:
            if safe:
                oracle += mass
            for action in safe:
                totals[action] += mass
        best = max(totals.values(), default=0.)
        private += best
        if sum(w for safe,w in items if safe) > best+1e-9:
            ambiguous += 1
    return private, oracle, ambiguous


def safety(board, actor):
    """The next decision is terminal if actor can already capture the enemy king."""
    if board.king(not actor) is None or board.is_attacked_by(actor,board.king(not actor)):
        return True, (), ()
    menu = fow_moves(board)
    safe = []
    for m in menu:
        board.push(m)
        if board.king(not actor) is None or not board.is_attacked_by(not actor,board.king(actor)):
            safe.append(m.uci())
        board.pop()
    return False, tuple(sorted(m.uci() for m in menu)), tuple(safe)


def action_risk(roots, move):
    events = {a:[] for a in ("uniform","attacking")}
    terminal_mass = dict.fromkeys(events,0.)
    root_mass = 1./len(roots)
    replies = 0
    for fen in roots:
        b=FowBoard(fen)
        actor=b.turn
        b.push_uci(move)
        if b.king(not actor) is None:
            for name in events:
                terminal_mass[name]+=root_mass
            continue
        if b.is_attacked_by(not actor,b.king(actor)):
            continue
        first=observation(b,actor)
        potential=[]
        for opp in fow_moves(b):
            b.push(opp)
            winning, menu, safe=safety(b,actor)
            key=(first,observation(b,actor),menu) if not winning else None
            attacks=not winning and b.is_attacked_by(not actor,b.king(actor))
            potential.append((winning,attacks,key,safe))
            b.pop()
        replies+=len(potential)
        if not potential:
            for name in events:
                terminal_mass[name]+=root_mass
            continue
        for name in events:
            selected=potential
            if name=="attacking":
                # Stress the tactical hypothesis: if a non-losing checking reply
                # exists, all mass goes to those replies in that possible world.
                selected=([r for r in potential if r[1]] or
                          [r for r in potential if not r[0]] or potential)
            mass=root_mass/len(selected)
            for winning,_,key,safe in selected:
                if winning:
                    terminal_mass[name]+=mass
                else:
                    events[name].append((key,safe,mass))
    result={}
    for name,items in events.items():
        private,oracle,ambiguous=combine(items)
        result[name]=dict(loss=1.-terminal_mass[name]-private, conflict=max(0.,oracle-private),
                          conflictingViews=ambiguous)
    return dict(weights=result, replies=replies)


def score_case(args):
    case,origin=args
    folder=ROOT/case["folder"]
    ply=case["ply"]
    row=next(r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==ply)
    wire=read(origin/case["id"]/(case["side"]+"-private.json"))
    view=wire["observations"][-1]
    roots=row["roots"]
    assert len(roots)>=4 and len({position_key(FowBoard(f)) for f in roots})==len(roots)
    for fen in roots:
        b=FowBoard(fen)
        assert b.turn==(case["side"]=="white") and observation(b,b.turn)==view
        assert set(case["actions"]) <= {m.uci() for m in fow_moves(b)}
    info=[action_risk(roots,a) for a in case["actions"]]
    delta={name:info[0]["weights"][name]["loss"]-info[1]["weights"][name]["loss"]
           for name in ("uniform","attacking")}
    conflict=info[0]["weights"]["attacking"]["conflict"]-info[1]["weights"]["attacking"]["conflict"]
    return dict(index=case["index"],game=case["originGame"],ply=ply,moves=case["actions"],
                roots=len(roots),actions=info,gains=delta,conflictReduction=conflict,
                switch=min(delta.values())>=.03 and conflict>=.01)


def main(path):
    p=read(path)
    with compute_slot(p["id"]):
        out=ROOT/p["output"]
        out.mkdir(exist_ok=False)
        for name,pin in p["hashes"].items():
            assert sha(ROOT/name)==pin,name
        save(out/"protocol.json",p)
        cases=read(ROOT/p["source"])["cases"]
        origin=ROOT/p["privateInputs"]
        # Disjoint safe menus in one observation make half of the equally
        # likely worlds unsavable. Revealing the world permits both defenses.
        assert combine([("same",["a"],.5),("same",["b"],.5)])==(.5,1.,1)
        assert combine([("one",["a"],.5),("two",["b"],.5)])==(1.,1.,0)
        assert combine([("same",["a","b"],.5),("same",["b","c"],.5)])==(1.,1.,0)
        with ProcessPoolExecutor(max_workers=4) as pool:
            choices=list(pool.map(score_case,[(c,origin) for c in cases.values()]))
        save(out/"private-choices.json",choices)
        outcomes=read(ROOT/p["outcomes"])
        rows={(r["job"]["parent"],r["job"]["opponent"],r["job"]["repeat"],r["job"]["action"]):r for r in outcomes}
        scores={}
        for opp in ("release","misty-resolve"):
            original=acting=0.
            for d in choices:
                i=d["index"]
                who=cases[str(i)]["side"]
                for rep in range(2):
                    pair=[rows[i,opp,rep,a] for a in (0,1)]
                    assert pair[0]["receipt"]==pair[1]["receipt"] and all(r["status"]=="complete" for r in pair)
                    pts=[.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(who=="white")) for r in pair]
                    original+=pts[0]
                    acting+=pts[int(d["switch"])]
            scores[opp]=dict(native=original,commonDefense=acting,comparisons=2*len(choices))
        changes=sum(d["switch"] for d in choices)
        save(out/"result.json",dict(positions=len(choices),switches=changes,scores=scores,
            upstreamBranches=len(rows),positiveConflict=sum(any(x["weights"]["attacking"]["conflict"]>1e-7 for x in d["actions"]) for d in choices),
            worthFreshTest=changes>=4 and all(v["commonDefense"]>v["native"] for v in scores.values())))
        print(json.dumps(read(out/"result.json")),flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]))
