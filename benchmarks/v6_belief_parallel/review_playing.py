"""Recount games from referee frames and inspect the registered slow-turn replays."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.rc1_paired_replies.review import classify_attacks
from benchmarks.v6_belief_parallel.playing import audit_replay, shared, SIDES
from benchmarks.v6_phase_clock.matrix import interval


def read(path):
    return json.loads(path.read_bytes())


def trace(folder,side):
    with gzip.open(folder/(side+".jsonl.gz"),"rt") as stream:
        return [json.loads(line) for line in stream]


def examine(folder,game,side,slow,rows):
    seat=SIDES.index(side)
    first=slow[0]
    ply=2*(first["decision"]-1)+seat
    before,after=game["frames"][ply:ply+2]
    _,terminal=classify_attacks(game)
    if terminal:
        loser=terminal["loser"]
        seq=(terminal["ply"]+1)//2
        loser_trace=rows if loser==side else trace(folder,loser)
        end=next((t for t in loser_trace if t["decision"]==seq),{})
        terminal.update(decisionSource=end.get("decisionSource"),beliefSeconds=end.get("beliefSeconds"),
                        clock=end.get("bank"),positions=end.get("positions"))
    return dict(game=folder.name,firstSlow=dict(ply=ply+1,move=after["move"],seconds=first["beliefSeconds"],
                bank=first["bank"],parents=first["beliefParentBoards"],source=first["decisionSource"],
                completedSearch=first.get("iterations",0),playerView=before[side],otherView=before[SIDES[1-seat]]),
                terminal=terminal,reason=game["reason"])


def common_prefix_times(games):
    """Compare live timings only while both matches have the same actual move history."""
    paired = []
    for (seed, color), arms in sorted(games.items()):
        one_moves, one_rows = arms["one"]
        two_moves, two_rows = arms["two"]
        shared_plies = 0
        for left, right in zip(one_moves, two_moves):
            if left != right:
                break
            shared_plies += 1
        for turn in sorted(one_rows.keys() & two_rows.keys()):
            if (turn - 1) * 2 + SIDES.index(color) > shared_plies:
                break
            left, right = one_rows[turn], two_rows[turn]
            if left["decisionSource"] != "search" or right["decisionSource"] != "search":
                continue
            if not right.get("beliefHelperBlocks"):
                continue
            assert left["positions"] == right["positions"]
            assert left["beliefParentBoards"] == right["beliefParentBoards"] >= 4096
            paired.append(dict(seed=seed, color=color, turn=turn, parents=left["beliefParentBoards"],
                               oneSeconds=left["beliefSeconds"], twoSeconds=right["beliefSeconds"]))
    return dict(games=len({(r["seed"], r["color"]) for r in paired}), turns=len(paired),
                oneSeconds=sum(r["oneSeconds"] for r in paired), twoSeconds=sum(r["twoSeconds"] for r in paired),
                pairs=paired)


def review(out):
    plan=read(out/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    build=read(out/"build.json")
    assert shared.sha(out/"brain")==build["binary"] and build["opponent"]==plan["remoteHashes"][plan["reserveBrain"]]
    for f,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if (ROOT/f).is_file():assert shared.sha(ROOT/f)==pin,f
    for f,pin in build["sources"].items():assert shared.sha(out/"sources"/f)==pin
    lanes=set(map(tuple,read(out/"allocation.json")["lanes"]))
    assert all(len(l)==4 for l in lanes) and len(set(sum((list(l) for l in lanes),[])))==4*len(lanes)
    replay_rows=[]; examples=[]; selected=Counter(); matched_games={}
    for stage,clock in (("safety",plan["safetyClock"]),("match",plan["clock"])):
        for spec in read(out/(stage+"-fixtures.json")):
            folder=out/stage/spec["id"]
            score=read(folder/"score.json");receipt=read(folder/"receipt.json")
            assert read(folder/"spec.json")==spec and all(score[k]==v for k,v in spec.items())
            assert read(folder/"worker/execution.json")["returncode"]==0 and tuple(read(folder/"worker/command.json")["cpuLane"]) in lanes
            side=spec["color"];arm=spec["arm"];seat=SIDES.index(side)
            assert receipt["clock"]==clock and receipt["roles"][seat]==arm and receipt["roles"][1-seat]=="reserve"
            for i,args in enumerate(receipt["commands"]):
                expected=2 if i==seat and arm=="two" else 1
                assert args[:2]==["env",f"FOW_BELIEF_THREADS={expected}"]
                assert int(args[args.index("--seed")+1])==spec[SIDES[i]+"Seed"]
                brain=plan["output"]+"/brain" if i==seat else plan["reserveBrain"]
                assert args[args.index("--brain")+1].endswith("/"+brain)
            with gzip.open(folder/"replay.json.gz","rt") as f:game=json.load(f)
            audit_replay(game,clock)
            points=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(seat==0))
            assert score["points"]==points and score["failedSide"]==game.get("failedSide")
            rows=trace(folder,side)
            moves=[f["move"] for f in game["frames"][seat+1::2]];n=min(len(rows),len(moves))
            assert len(moves)-1<=len(rows)<=len(moves)+int(game.get("failedSide")==side)
            assert [r["move"] for r in rows[:n]]==moves[:n]
            rows=rows[:n]
            if stage == "match":
                game_pair = matched_games.setdefault((spec["seed"], side), {})
                game_pair[arm] = ([frame["move"] for frame in game["frames"][1:]],
                                  {r["decision"]: r for r in rows})
            slow=[r for r in rows if r.get("beliefSeconds",0)>4]
            assert [r["decision"] for r in slow]==score["slowTurns"]
            large_updates = [r for r in slow if r.get("beliefParentBoards", 0) >= 4096
                             and (arm == "one" or r.get("beliefHelperBlocks", 0) > 0)]
            cpu_totals = Counter()
            for update in large_updates:
                for key in ("beliefSeconds", "beliefCoordinatorCpu", "beliefHelperCpu", "beliefMergeSeconds"):
                    cpu_totals[key] += update[key]
            banks=[r["bank"] for r in rows]
            if stage=="match" and points!=.5 and slow and selected[arm,points]<2:
                examples.append(examine(folder,game,side,slow,rows));selected[arm,points]+=1
            terminal_source = None
            if stage == "match" and points == 0 and game["reason"] == "King capturable":
                last_ply = game["frames"][-1]["ply"]
                assert (last_ply-1) % 2 == seat
                decision = (last_ply+1)//2
                terminal_source = next((r["decisionSource"] for r in rows if r["decision"] == decision),
                                       "unlogged")
            replay_rows.append(dict(**spec,points=points,failedSide=game.get("failedSide"),below20=min(banks)<20,
                    moves=len(moves),unlogged=len(moves)-n,slow=len(slow),slowSeconds=sum(r["beliefSeconds"] for r in slow),
                    reserve=max((r.get("reserveSuccesses",0) for r in rows),default=0),sources=score["sources"],
                    helpers=score["helperTurns"],rss=score["peakSampledRSS"][side],minBank=min(banks),
                    largeCount=len(large_updates),largeUpdateTimes=cpu_totals,terminalSource=terminal_source))
    safety=[r for r in replay_rows if r["stage"]=="safety"];assert len(safety)==8 and not any(r["failedSide"] for r in safety)
    summary=read(out/"summary.json");arms={};pair_scores={}
    for arm in ("one","two"):
        cell=[r for r in replay_rows if r["stage"]=="match" and r["arm"]==arm]
        assert len(cell)==50 and len({(r["seed"],r["color"]) for r in cell})==50
        points=sum(r["points"] for r in cell);wdl=[sum(r["points"]==x for r in cell) for x in (1,.5,0)]
        assert summary["arms"][arm]["points"]==points and summary["arms"][arm]["wdl"]==wdl
        pair_scores[arm]=[sum(r["points"] for r in cell if r["seed"]==s)/2 for s in sorted({r["seed"] for r in cell})]
        counter=Counter()
        for r in cell:counter.update(r["sources"])
        large_times = Counter()
        for r in cell:
            large_times.update(r["largeUpdateTimes"])
        arms[arm]=dict(points=points,wdl=wdl,forfeits=sum(bool(r["failedSide"]) for r in cell),
                gamesBelow20=sum(r["below20"] for r in cell),medianMinimumBank=median(r["minBank"] for r in cell),
                moves=sum(r["moves"] for r in cell),unlogged=sum(r["unlogged"] for r in cell),sources=dict(counter),
                slowTurns=sum(r["slow"] for r in cell),gamesWithHelper=sum(r["helpers"]>0 for r in cell),
                peakSampledGiB=max(r["rss"] for r in cell)/2**30,
                largeSlowUpdates=sum(r["largeCount"] for r in cell),largeUpdateTimes=dict(large_times),
                kingExposingLossesBySource=dict(Counter(r["terminalSource"] for r in cell if r["terminalSource"])))
    diff=interval([t-o for o,t in zip(pair_scores["one"],pair_scores["two"],strict=True)])
    assert diff==summary["gain"]
    result=dict(safety=8,match=100,arms=arms,gain=diff,examples=examples,
                commonPrefixTimings=common_prefix_times(matched_games),program=shared.sha(Path(__file__)))
    shared.save(out/"replay-audit.json",result)
    return result


if __name__=="__main__":
    with compute_slot("Audit two-thread v6 matches and registered slow decisions"):
        r=review(Path(sys.argv[1]));print(json.dumps({k:r[k] for k in ("arms","gain")},indent=2))
