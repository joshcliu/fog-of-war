"""Freeze choices from one player's observations, then audit private draw bounds and paired outcomes."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]

import chess
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.shortlist_value import family, interval, OPPONENTS
from benchmarks.king_information.policy import native_pair
from benchmarks.position_leverage.geometry import can_reset, measure, quiet_counts, quiet_upper
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha


def get_game(roster, spec):
    folder = ROOT/roster["output"]/spec["id"]/"game"
    return folder, read(folder/"replay.json")["frames"]


def private_choices(folder, frames, side, metrics, *, draw=False, native=False, case=None):
    white = side=="white"
    stream = Stream(side)
    rows = {r["ply"]:r for r in map(json.loads,(folder/metrics).read_text().splitlines())}
    upper = 0
    prior = None
    own_action = None
    counters = []
    selected = None
    for t,frame in enumerate(frames[:-1]):
        view = frame[side]
        if t:
            upper = quiet_upper(prior,view,white,own_action,upper)
        prior, own_action = view, None
        info = stream.observe(view,frame["clocks"][int(not white)])
        if info is None:
            continue
        row = rows[t]
        own_action = row["move"]
        if draw:
            possible = upper>=90 and len({can_reset(view,m,white) for m in info["legal"]})==2
            counters.append((t,upper,possible))
        if selected is None and (native or case is not None):
            actions = native_pair(row) if native else (case["actions"] if t==case["ply"] else None)
            if actions:
                assessment = measure(row,view,info["legal"],actions)
                if case is not None or assessment["switch"]:
                    selected = dict(ply=t,actions=actions,**assessment)
        stream.record(own_action)
        if not draw and selected is not None:
            break
    return selected,counters


def verify_draw(roster, spec, record):
    _,frames = get_game(roster,spec)
    counts = {p:(b,flag) for p,b,flag in record["counters"]}
    board = FowBoard()
    true_max = 0
    near = []
    for t,frame in enumerate(frames):
        if t:
            board.push_uci(frame["move"])
        if t in counts:
            upper,possible = counts[t]
            assert board.halfmove_clock<=upper
            true_max = max(true_max,board.halfmove_clock)
            if possible and board.halfmove_clock>=90:
                near.append(t)
    return dict(id=spec["id"],family=record["family"],origin=roster["id"],
                privateFlag=any(v[1] for v in counts.values()),
                upperMaximum=max(b for b,_ in counts.values()), actualMaximum=true_max, qualifiedPlies=near)


def outcome_review(branch, decisions, splits, rows):
    cases = [c for c in branch["cases"].values() if c["split"] in splits]
    selected = {c["index"] for c in cases}
    pairs = {}
    for r in rows:
        j = r["job"]
        if j["parent"] not in selected:
            continue
        assert j==branch["jobs"][j["index"]] and r["status"]=="complete"
        side = branch["cases"][str(j["parent"])]["side"]
        assert r["result"] in ("1-0","0-1","1/2-1/2")
        point = .5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(side=="white"))
        k = j["parent"],j["opponent"],j["repeat"]
        a = pairs.setdefault(k,{})
        assert j["action"] not in a
        a[j["action"]] = (r["receipt"],j["seed"],point)
    assert len(pairs)==8*len(cases)
    stats = {}
    for opponent in OPPONENTS:
        by_family = defaultdict(list)
        base = changed = 0.
        for c in cases:
            switch = int(decisions[str(c["index"])]["switch"])
            for repeat in range(4):
                arms = pairs[c["index"],opponent,repeat]
                assert set(arms)=={0,1} and arms[0][:2]==arms[1][:2]
                a,b=arms[0][2],arms[switch][2]
                base+=a
                changed+=b
                by_family[family(c)].append(b-a)
        gains={k:mean(v) for k,v in by_family.items()}
        stats[opponent]=dict(comparisons=len(cases)*4, nativePoints=base, rulePoints=changed,
                              familyGain=mean(gains.values()), paired95=interval(gains))
    return dict(cases=len(cases),measured=sum(decisions[str(c["index"])]["measured"] for c in cases),
                switches=sum(decisions[str(c["index"])]["switch"] for c in cases),opponents=stats)


def main(planfile):
    plan = read(planfile)
    for path,digest in plan["pins"].items():
        assert sha(ROOT/path)==digest,path
    folder = ROOT/plan["out"]
    folder.mkdir(exist_ok=False)
    save(folder/"protocol.json",plan)
    private = {}
    spec_by_key = {}
    for path in plan["drawPlans"]:
        roster=read(ROOT/path)
        confirm = "confirmation" in roster and "recovery-confirmation" in roster["id"]
        games = roster["confirmation"] if confirm else [g for g in roster["games"] if g["stage"]=="population"]
        for spec in games:
            directory,frames = get_game(roster,spec)
            metrics = "opponent-metrics.jsonl" if confirm else "candidate.jsonl"
            launch=read((directory/metrics).with_suffix(".launch.json"))
            assert launch["candidate"]=="Fogitos v5 — combined correctness repair" and read(directory/"audit.json")["passed"]
            first=json.loads((directory/metrics).read_text().splitlines()[0])
            side = "black" if first["ply"]%2 else "white"
            _,counts = private_choices(directory,frames,side,metrics,draw=True)
            key = roster["id"]+"/"+spec["id"]
            private[key]=dict(counters=counts,family=[roster["id"],spec["seed"]])
            spec_by_key[key] = roster,spec
    save(folder/"draw-private.json",private)
    supply = {}
    source = read(ROOT/plan["nativeSupply"])
    for spec in source["games"]:
        if spec["stage"]!="population":
            continue
        directory,frames=get_game(source,spec)
        assert read(directory/"audit.json")["passed"]
        pick,_=private_choices(directory,frames,spec["color"],"candidate.jsonl",native=True)
        if pick:
            supply[spec["id"]]=dict(side=spec["color"],family=[spec["opponent"],spec["seed"]],**pick)
    save(folder/"native-private.json",supply)
    branch=read(ROOT/plan["branches"]/"protocol.json")
    decisions={}
    for c in branch["cases"].values():
        directory=ROOT/plan["branchesSource"]/c["originGame"]/"game"
        frames=read(directory/"replay.json")["frames"]
        chosen,_=private_choices(directory,frames,c["side"],"candidate.jsonl",case=c)
        assert chosen is not None and chosen["actions"]==c["actions"]
        decisions[str(c["index"])]=chosen
    save(folder/"paired-private.json",decisions)

    audits=[verify_draw(*spec_by_key[k],r) for k,r in private.items()]
    save(folder/"draw-audit.json",audits)
    qualified=[r for r in audits if r["qualifiedPlies"]]
    draw_result=dict(games=len(audits), positions=sum(len(r["counters"]) for r in private.values()),
                     privateFlags=sum(r["privateFlag"] for r in audits), nearGames=len(qualified),
                     origins=len({r["origin"] for r in qualified}),families=len({tuple(r["family"]) for r in qualified}),
                     maximumTrueHalfmoves=max(r["actualMaximum"] for r in audits))
    draw_result["passed"]=draw_result["origins"]>=2 and draw_result["families"]>=4
    factual=[]
    legal_uci=chess.Move.from_uci
    for game,choice in supply.items():
        frames=read(ROOT/source["output"]/game/"game/replay.json")["frames"]
        board=FowBoard()
        for f in frames[1:choice["ply"]+1]:
            board.push_uci(f["move"])
        counts=quiet_counts(board,[legal_uci(m) for m in choice["actions"]])
        factual.append(dict(game=game,counts=counts,proposal=choice))
    save(folder/"native-audit.json",factual)
    actual_gain=[r["counts"][0]-r["counts"][1] for r in factual if r["counts"] is not None]
    arms=read(ROOT/plan["branches"]/"rows.json")
    validation=outcome_review(branch,decisions,{"validation"},arms)
    passes=validation["switches"]>=2 and all(a["familyGain"]>0 for a in validation["opponents"].values())
    result=dict(draw=draw_result,native=dict(games=sum(g["stage"]=="population" for g in source["games"]),
                switches=len(supply),families=len({tuple(s["family"]) for s in supply.values()}),
                factualQuiet=len(actual_gain), fewer=sum(x>0 for x in actual_gain),
                same=sum(x==0 for x in actual_gain), more=sum(x<0 for x in actual_gain)),
                validation=validation,openedTest=passes)
    if passes:
        result["test"]=outcome_review(branch,decisions,{"test"},arms)
    save(folder/"result.json",result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    with compute_slot("test private fifty-move warning and king-space choice on frozen games"):
        main(Path(sys.argv[1]))
