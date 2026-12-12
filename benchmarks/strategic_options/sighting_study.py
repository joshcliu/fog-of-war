"""Compare private sighting-guided rollback with equal-clock unguided replay."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("sighting_recovery.json")
SOURCE = Path(__file__).with_name("sighting_recovery.cpp")


def digest(value):
    return sha256(value.encode()).hexdigest()


def menus(row):
    if row["currentWorlds"] <= 0 or row["snapshot"]["digest"] != row["digest"]:
        return []
    if row["snapshot"]["endpoint"] != row["ply"] or row["endpoint"] != row["ply"]:
        return []
    return list(dict.fromkeys(row["roots"]))[:32]


def private_segment(frames, start, stop, side):
    views = [f[side] for f in frames[start:stop+1]]
    own = [frames[t+1]["move"] if (t%2 == 0) == (side == "white") else "-" for t in range(start,stop)]
    return dict(views=views, own=own)


def gather(design):
    cases, supply = [], Counter()
    dev_seeds, dev_openings, holdout_seats, holdout_openings = set(),set(),set(),set()
    for index, source in enumerate([design["developmentSource"], *design["holdoutSources"]]):
        split = "development" if index == 0 else "holdout"
        cohort = ROOT/source
        games = sorted(read(cohort/"protocol.json")["games"], key=lambda g:digest(g["arm"]+"/"+g["id"]))
        for g in games:
            if g["stage"] != "population": continue
            folder = cohort/g["arm"]/g["id"]/"game"
            side = g["color"] if index == 0 else ("black" if g["color"]=="white" else "white")
            if index: assert g["opponent"] == "frozen"
            frames=read(folder/"replay.json")["frames"]
            opening=digest(" ".join(f["move"] for f in frames[1:9]))
            supply[split+" games inspected"]+=1
            if index==0:
                dev_seeds.add(g["seed"]);dev_openings.add(opening)
            elif g["seed"] in dev_seeds or opening in dev_openings:
                supply["holdout overlaps development"]+=1
                continue
            log=folder/("candidate.jsonl" if index==0 else "opponent.jsonl")
            with log.open() as stream: rows=list(map(json.loads,stream))
            zero=next((r["ply"] for r in rows if r["currentWorlds"]==0),None)
            if zero is None:
                supply[split+" no zero"]+=1
                continue
            if index and (opening in holdout_openings or (g["seed"],side) in holdout_seats):
                supply["holdout duplicate origin"]+=1
                continue
            if index:
                holdout_openings.add(opening);holdout_seats.add((g["seed"],side))
            supply[split+" first onsets"]+=1
            lookup={r["ply"]:r for r in rows}
            older=next((r for r in reversed(rows) if 8<=zero-r["ply"]<=12 and menus(r)),None)
            ident=cohort.name+"/"+g["arm"]+"/"+g["id"]
            case=dict(id=ident,source=str(folder.relative_to(ROOT)),split=split,side=side,seed=g["seed"],opening=opening,
                      end=zero,logHash=sha(log),replayHash=sha(folder/"replay.json"))
            cases.append(case)
            if older is None:
                supply[split+" missing earlier roots"]+=1
                continue
            begin=older["ply"]
            roots=menus(older)
            recent=menus(lookup[zero-2]) if zero-2 in lookup else []
            for ts,panel in [(begin,roots),(zero-2,recent)]:
                assert all(observation(FowBoard(f),side=="white")==frames[ts][side] for f in panel)
            case.update(begin=begin,roots=roots,recent=recent,initial=private_segment(frames,begin,zero,side),
                        future=[private_segment(frames,t,t+2,side) for t in (zero,zero+2) if t+2 in lookup])
    return cases,dict(supply)


def call_kernel(binary, side, segment, starts, recent, guided, seconds, seed):
    views,own=segment["views"],segment["own"]
    assert len(views)==len(own)+1 and len(starts)<=32
    header=[int(side=="white"),int(guided),seconds,seed,len(own),len(starts),len(recent),len(own)-2 if recent else -1]
    data=[" ".join(map(str,header)),*views,*own,*[r["fen"] for r in starts],*recent]
    for root in starts:
        data.extend([str(len(root["earlier"])),*root["earlier"]])
    wire="\n".join(data)+"\n"
    began=monotonic()
    proc=subprocess.run([str(binary)],input=wire,text=True,check=True,capture_output=True,timeout=seconds+3)
    wall=monotonic()-began
    lines=proc.stdout.splitlines()
    secs,work,depth,cut,target,square,kind,contradiction,count,first,truncated,discriminating=lines[0].split()
    report=dict(seconds=float(secs),processSeconds=wall,visited=int(work),depth=int(depth),interrupted=bool(int(cut)),
                targetPly=int(target),targetSquare=int(square),targetKind=int(kind),fromContradiction=bool(int(contradiction)),
                endpoints=int(count),firstWitnessSeconds=None if float(first)<0 else float(first),
                truncatedLevels=int(truncated),rankedTruncations=int(discriminating),witnesses=[])
    assert len(lines)==int(count)+1
    endpoints=[]
    for line in lines[1:]:
        tokens=line.split()
        parent=int(tokens[0])
        root=starts[parent]
        moves=tokens[7:]
        assert len(moves)==len(own)
        board=FowBoard(root["fen"])
        before=list(root["earlier"])
        reps=Counter(position_key(FowBoard(f)) for f in before)
        reps[position_key(board)]+=1
        for i,uci in enumerate(moves):
            assert observation(board,side=="white")==views[i] and outcome(board,reps) is None
            m=chess.Move.from_uci(uci)
            assert m in fow_moves(board) and (own[i]=="-" or own[i]==uci)
            before.append(board.fen(en_passant="fen",promoted=True))
            board.push(m);reps[position_key(board)]+=1
        fen=" ".join(tokens[1:7])
        assert observation(board,side=="white")==views[-1] and outcome(board,reps) is None
        assert board.fen(en_passant="fen",promoted=True)==fen
        endpoints.append(dict(fen=fen,earlier=before))
        report["witnesses"].append(dict(parent=parent,moves=moves,fen=fen))
    assert len(set(x["fen"] for x in endpoints))==len(endpoints)
    return report,endpoints


def run_case(case,binary):
    if "roots" not in case:return dict(id=case["id"],split=case["split"],missing=True)
    initial=[dict(fen=f,earlier=[]) for f in case["roots"]]
    order=["unguided","guided"]
    key=int(digest(case["id"])[:16],16)
    if key%2:order.reverse()
    reports={}
    # No API parameter carries the player's subsequent observations into the initial recovery.
    for arm in order:
        receipt,boards=call_kernel(binary,case["side"],case["initial"],initial,case["recent"],arm=="guided",1.,key)
        reports[arm]=dict(initial=receipt,follow=[])
        for seg in case["future"]:
            if not boards:break
            check,boards=call_kernel(binary,case["side"],seg,boards,[],False,.5,key)
            reports[arm]["follow"].append(check)
    return dict(id=case["id"],split=case["split"],side=case["side"],seed=case["seed"],end=case["end"],
                futureTurns=len(case["future"]),arms=reports)


def qualify(binary):
    # Construct transcripts from the rules only. The single-root arm must reach the known true board
    # when the whole short support fits. Include castling, promotion and en-passant.
    fixtures=[(chess.STARTING_FEN,["e2e4","e7e5"],"white"),
              ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",["e1g1"],"white"),
              ("7k/P7/8/8/8/8/8/1K6 w - - 0 1",["a7a8n"],"white"),
              ("7k/8/8/3pP3/8/8/8/K7 w - d6 0 1",["e5d6"],"white")]
    runs=0
    for fen,moves,side in fixtures:
        b=FowBoard(fen)
        views=[observation(b,True)];own=[]
        for text in moves:
            m=chess.Move.from_uci(text)
            assert m in fow_moves(b)
            own.append(text if b.turn else "-")
            b.push(m);views.append(observation(b,True))
        for guided in (False,True):
            _,ends=call_kernel(binary,side,dict(views=views,own=own),[dict(fen=fen,earlier=[])],[],guided,1.,97)
            assert b.fen(en_passant="fen",promoted=True) in [r["fen"] for r in ends]
            runs+=1
    # White can see d4 only after Kc3. A later sample containing just the a7 rook
    # cannot explain it, while an earlier panel retaining the d4 rook can.
    true_fen="7k/8/8/8/3r4/8/2K5/8 w - - 0 1"
    other_fen="7k/r7/8/8/8/8/2K5/8 w - - 0 1"
    b=FowBoard(true_fen)
    views=[observation(b,True)]
    assert views[0]==observation(FowBoard(other_fen),True)
    for text in ("c2c3","h8h7"):
        b.push_uci(text);views.append(observation(b,True))
    segment=dict(views=views,own=["c2c3","-"])
    for roots in ([other_fen],[other_fen,true_fen]):
        for guided in (False,True):
            report,ends=call_kernel(binary,"white",segment,[dict(fen=f,earlier=[]) for f in roots],[other_fen],guided,1.,211)
            assert bool(ends)==(true_fen in roots)
            if guided:
                assert report["fromContradiction"] and report["targetSquare"]==chess.D4 and report["targetKind"]==3
            runs+=1
    return runs


def summary(cases,rows):
    out={}
    for split in ("development","holdout"):
        part=[r for r in rows if r["split"]==split and not r.get("missing")]
        scores={};timing_errors=0
        for arm in ("unguided","guided"):
            initial=[r["arms"][arm]["initial"] for r in part]
            survivors=[r["arms"][arm]["follow"] for r in part]
            scores[arm]=dict(initial=sum(x["endpoints"]>0 for x in initial),
                twoTurns=sum(len(x)==2 and x[-1]["endpoints"]>0 for x in survivors),
                localized=sum(x["fromContradiction"] for x in initial),
                medianSeconds=median(x["seconds"] for x in initial) if initial else None,
                witnesses=sum(x["endpoints"] for x in initial))
            for r in part:
                rep=r["arms"][arm]
                for item,budget in [(rep["initial"],1.),*[(f,.5) for f in rep["follow"]]]:
                    timing_errors+=int(item["processSeconds"]>budget+.02)
        available=sum(r["futureTurns"]==2 for r in part)
        discordant=Counter()
        for r in part:
            survived=[len(r["arms"][a]["follow"])==2 and r["arms"][a]["follow"][-1]["endpoints"]>0 for a in ("unguided","guided")]
            if survived[0]!=survived[1]:discordant["guided only" if survived[1] else "unguided only"]+=1
        out[split]=dict(eligible=len(part),fullFollowup=available,arms=scores,discordant=dict(discordant),
                        budgetErrors=timing_errors,passed=available>=12 and not timing_errors and
                        scores["guided"]["twoTurns"]>=scores["unguided"]["twoTurns"]+3)
    return out


def run(plan):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        try:
            pins={**plan["hashes"],**plan["remoteHashes"]}
            for name,h in pins.items(): assert sha(ROOT/name)==h,name
            binary=out/"recover"
            flags=["c++","-O3","-std=c++17",str(SOURCE),"-o",str(binary)]
            subprocess.run(flags,check=True)
            save(out/"build.json",dict(binary=sha(binary),compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],flags=flags,refereeChecks=qualify(binary)))
            cases,supply=gather(read(DESIGN))
            save(out/"cases.json",cases)
            # The native process is single-threaded. Each batch worker gets its own physical core.
            from benchmarks.continual_search.resources import hardware
            hw=hardware(plan["resources"],min(24,len(cases)))
            save(out/"hardware.json",hw)
            lanes=[lane[0] for lane in hw["lanes"]]
            blocks=[cases[i::len(lanes)] for i in range(len(lanes))]
            with ProcessPoolExecutor(max_workers=len(blocks)) as workers:
                groups=list(workers.map(run_lane, blocks,[str(binary)]*len(blocks),lanes))
            rows=[r for group in groups for r in group]
            save(out/"sealed.json",rows)
            reviews=summary(cases,rows)
            for name,h in pins.items(): assert sha(ROOT/name)==h,name
            save(out/"review.json",dict(supply=supply,bySplit=reviews,sealed=sha(out/"sealed.json"),inputs=sha(out/"cases.json"),
                                        binary=sha(binary),workers=len(blocks)))
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error)))
            raise


def run_lane(cases,binary,cpu):
    os.sched_setaffinity(0,{cpu})
    return [run_case(c,binary) for c in cases]


def register():
    from datetime import datetime, timezone
    design=read(DESIGN)
    base=read(ROOT/design["developmentSource"]/"protocol.json")
    job="sketch5-sighting-rollback-2026-11-17-v1"
    source_pins={str(path.relative_to(ROOT)):sha(path) for path in (SOURCE,DESIGN,Path(__file__).resolve())}
    for name in ("native/belief.cpp","vendor/mit-starter/referee.py","benchmarks/compute_slot.py",
                 "benchmarks/submission_composition/study.py","benchmarks/continual_search/resources.py",
                 "benchmarks/misty_issue_combination/parallel_remainder.py","benchmarks/misty_issue_combination/remainder.py",
                 "benchmarks/sketch5_parallel.py"):
        source_pins[name]=sha(ROOT/name)
    remote_pins={}
    for i,source in enumerate([design["developmentSource"],*design["holdoutSources"]]):
        folder=ROOT/source
        files=[folder/"protocol.json",folder/"review.json"]
        for g in read(files[0])["games"]:
            if g["stage"]=="population":
                game=folder/g["arm"]/g["id"]/"game"
                files.extend([game/"replay.json",game/("opponent.jsonl" if i else "candidate.jsonl")])
        remote_pins.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    plan=dict(id=job,registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+job,
              python=base["python"],runner=str(Path(__file__).resolve().relative_to(ROOT)),
              resources=dict(base["resources"],maximumWorkers=24,rssGateGiB=2),hashes=source_pins,remoteHashes=remote_pins)
    where=ROOT/"benchmarks/plans"/(job+".json")
    with where.open("x") as f: json.dump(plan,f,indent=2);f.write("\n")
    print(job,len(remote_pins),"frozen input hashes")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path)
    ap.add_argument("--local-preflight",type=Path)
    ap.add_argument("--register",action="store_true")
    args=ap.parse_args()
    if args.register:
        with compute_slot("seal the observation-guided recovery protocol and exact replay bytes"):
            register()
    elif args.local_preflight:
        with compute_slot("compile and cross-check the native private sighting probe"):
            args.local_preflight.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run(["c++","-O3","-std=c++17",str(SOURCE),"-o",str(args.local_preflight)],check=True)
            print("Referee comparisons:",qualify(args.local_preflight))
    else:run(read(args.plan))
