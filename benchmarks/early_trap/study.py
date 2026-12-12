"""Fit an alarm quota on archived private decisions, then audit untouched seed families."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.defensive_time.probe import warning
from benchmarks.early_trap.policy import TrapOracle,decide
from benchmarks.early_trap.qualify import check,reference

def phase(ply):
    return sum(ply>=cut for cut in (24,64,120))

def source_game(item):
    path=ROOT/item["folder"]
    return read(path/"replay.json"),[json.loads(s) for s in (path/"candidate.jsonl").read_text().splitlines()]

def measure_game(args):
    item,lib=args
    oracle=TrapOracle(lib)
    # Wire telemetry only. This process never reads referee boards or subsequent moves.
    path=ROOT/item["folder"]/"candidate.jsonl"
    rows=[]
    for line in path.open():
        r=json.loads(line)
        start=monotonic()
        decision=decide(r,oracle)
        ms=(monotonic()-start)*1000
        details=decision["actions"].get(r["move"])
        alarm=warning(r)
        g=r.get("kingGuard") or {}
        native_risk=g["counts"][r["move"]][1]/g["worlds"] if alarm else 0.
        assert not (details and abs(details["immediate"]-native_risk)>1e-10)
        rows.append(dict(ply=r["ply"],native=r["move"],candidate=decision["candidate"],originalAlarm=alarm,
                         score=details["score"] if details else native_risk,immediate=native_risk,
                         nativeTraps=details["traps"] if details else 0,actions=decision["actions"],
                         status=decision["status"],elapsedMs=ms,phase=phase(r["ply"]),tie=hashlib.sha256(
                             f"early-trap-v1|{item['id']}|{r['ply']}".encode()).hexdigest()))
    return item["id"],rows

def cut(rows):
    ordered=sorted(((r["score"],r["tie"]) for r in rows),reverse=True)
    k=sum(r["originalAlarm"] for r in rows)
    return ordered[k-1] if k else (2.,"")

def forced_now(board,reps):
    # Called on a genuinely reached current board. Any draw or win is an escape.
    side=board.turn
    for action in fow_moves(board):
        board.push(action)
        key=position_key(board)
        reps[key]+=1
        end=outcome(board,reps)
        reps[key]-=1
        board.pop()
        if end is None or end[0]!=("0-1" if side else "1-0"):
            return False
    return True

def audit_game(item, private_rows, oracle, cutoffs):
    g,native_rows=source_game(item)
    assert [r["ply"] for r in native_rows]==[r["ply"] for r in private_rows]
    frames=g["frames"]
    board=FowBoard()
    reps=Counter({position_key(board):1})
    previous=None
    byply={r["ply"]:r for r in private_rows}
    comparisons=[]
    for ply,frm in enumerate(frames[:-1]):
        move=frames[ply+1]["move"]
        if ply in byply:
            r=byply[ply]
            assert move==r["native"] and (item["side"]=="white")==board.turn
            if previous is not None:
                previous["nextReached"]=True
                previous["nextForced"]=forced_now(board,reps)
                previous["nextLost"]=(g["reason"]=="King capturable" and ply==len(frames)-2 and
                                      g["result"]==("0-1" if board.turn else "1-0"))
                assert not previous["nextForced"] or previous["nextLost"]
            previous=r
            r.update(nextReached=False,nextForced=False,nextLost=False)
            fixed=(r["score"],r["tie"])>=tuple(cutoffs[str(r["phase"])])
            if fixed and r["native"]!=r["candidate"]:
                fen=board.fen(en_passant="fen",promoted=True)
                counts=[oracle.counts(fen,a) for a in (r["native"],r["candidate"])]
                comparisons.append(dict(ply=ply,actions=[r["native"],r["candidate"]],counts=counts,
                    nativeDanger=bool(counts[0][0] or counts[0][2]),candidateDanger=bool(counts[1][0] or counts[1][2]),
                    nativePrivate=r["actions"][r["native"]],candidatePrivate=r["actions"][r["candidate"]]))
        board.push_uci(move)
        reps[position_key(board)]+=1
    return comparisons

def summarize(items, allrows, changes, fixed):
    games=[i["id"] for i in items]
    quota={p:cut([r for game in games for r in allrows[game] if r["phase"]==p]) for p in range(4)}
    counts=Counter()
    comparison=Counter()
    by_family=defaultdict(Counter)
    for i in items:
        game=i["id"]
        family=by_family[(i["seed"],i["opponent"])]
        for r in allrows[game]:
            counts["decisions"]+=1
            counts["withRoots"]+=bool(r["actions"])
            counts["incompatibleRoots"]+=int(r["status"]=="incompatible root")
            counts["nextForced"]+=r["nextForced"]
            counts["nextLost"]+=r["nextLost"]
            counts["nativeTrapExists"]+=bool(r["nativeTraps"])
            for mode,active in (("original",r["originalAlarm"]),("matched",(r["score"],r["tie"])>=quota[r["phase"]]),
                            ("fixed",(r["score"],r["tie"])>=tuple(fixed[str(r["phase"])]))):
                if active:
                    counts[mode+"Alerts"]+=1
                    for key in ("nextForced","nextLost"):
                        counts[mode+key]+=r[key]
                        family[mode+key]+=r[key]
        comparison["gamesWithSwitches"]+=bool(changes[game])
        for row in changes[game]:
            n,a=row["counts"]
            comparison["switched"]+=1
            comparison["avoided"]+=row["nativeDanger"] and not row["candidateDanger"]
            comparison["introduced"]+=row["candidateDanger"] and not row["nativeDanger"]
            comparison["immediateAvoided"]+=bool(n[0] and not a[0])
            comparison["immediateIntroduced"]+=bool(a[0] and not n[0])
    assert counts["matchedAlerts"]==counts["originalAlerts"]
    rng=random.Random(121207057)
    deltas={}
    for key in ("nextForced","nextLost"):
        ds=[f["matched"+key]-f["original"+key] for f in by_family.values()]
        boot=sorted(sum(rng.choices(ds,k=len(ds))) for _ in range(5000))
        deltas[key]=dict(extra=sum(ds),pairedFamilyInterval=[boot[124],boot[4874]])
    return dict(games=len(games),families=len(by_family),counts=dict(counts),changes=dict(comparison),deltas=deltas)

def main(planfile):
    p=read(planfile)
    with compute_slot(p["id"]):
        out=ROOT/p["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        pins={**p["hashes"],**p["remoteHashes"]}
        for name,d in pins.items():
            assert sha(ROOT/name)==d,name
        lib=out/"early_trap.so"
        args=["c++","-std=c++17","-O3","-fPIC","-shared","benchmarks/early_trap/trap.cpp","-o",str(lib)]
        subprocess.run(args,cwd=ROOT,check=True)
        cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else list(range(os.cpu_count()))
        n=min(p["maxWorkers"],len(cpus))
        save(out/"hardware.json",dict(affinity=cpus,workers=n,compiler=subprocess.check_output(["c++","--version"],text=True),
             build=args,binarySha256=sha(lib),load=os.getloadavg(),gpu=0))
        specs=[]
        keys=set()
        filters=Counter()
        for name in p["cohorts"]:
            ro=read(ROOT/"results"/name/"protocol.json")
            assert ro["archiveSha256"]==p["frozen"]
            for j in ro["games"]:
                if j["stage"]!="population":continue
                folder="results/"+name+"/"+j["id"]+"/game"
                # Only use the move sequence as a deduplication key, before all scoring.
                f=read(ROOT/folder/"replay.json")["frames"]
                key=(j["color"],tuple(x["move"] for x in f[1:]))
                if key in keys:
                    filters[name]+=1
                    continue
                keys.add(key)
                specs.append(dict(id=name+"/"+j["id"],folder=folder,side=j["color"],seed=j["seed"],opponent=j["opponent"],cohort=name))
        assert len({(s["cohort"],s["seed"],s["opponent"]) for s in specs})==len({(s["seed"],s["opponent"]) for s in specs})
        oracle=TrapOracle(lib)
        fixtures=[]
        for s in specs[::max(1,len(specs)//40)]:
            stream=map(json.loads,(ROOT/s["folder"]/"candidate.jsonl").read_text().splitlines())
            row=next((r for r in stream if r["ply"]>=22 and r.get("roots")),None)
            if row:fixtures.append((row["roots"][0],row["move"]))
        save(out/"parity.json",check(oracle,fixtures))
        print("Verified",len(fixtures)+6,"rules fixtures. Starting",len(specs),"games on",n,"workers.",flush=True)
        archive=out/"private-scores"
        archive.mkdir()
        frozen={}
        with ProcessPoolExecutor(n) as pool:
            for idx,(game,rows) in enumerate(pool.map(measure_game,[(s,lib) for s in specs],chunksize=1)):
                assert game==specs[idx]["id"]
                file=archive/f"{idx:03d}.json"
                save(file,rows)
                frozen[game]=sha(file)
        derivation=set(p["discovery"])
        # Calibrate using private values only. Both the features and thresholds are sealed before attaching any outcomes.
        allrows={s["id"]:read(archive/f"{i:03d}.json") for i,s in enumerate(specs)}
        cutoff={str(ph):cut([r for s in specs if s["cohort"] in derivation for r in allrows[s["id"]] if r["phase"]==ph]) for ph in range(4)}
        save(out/"seal.json",dict(cutoffs=cutoff,inputs=frozen,duplicates=dict(filters),games=specs))
        changes={s["id"]:audit_game(s,allrows[s["id"]],oracle,cutoff) for s in specs}
        save(out/"alternatives.json",changes)
        bycohort={name:summarize([s for s in specs if s["cohort"]==name],allrows,changes,cutoff) for name in p["cohorts"]}
        test=[bycohort[name] for name in p["validation"]]
        passed=(all(x["deltas"]["nextForced"]["extra"]>=1 for x in test) and
                sum(x["deltas"]["nextLost"]["extra"] for x in test)>=0 and
                all(x["changes"].get("gamesWithSwitches",0)>=6 and x["changes"].get("avoided",0)>x["changes"].get("introduced",0)
                    and x["changes"].get("immediateIntroduced",0)<=x["changes"].get("immediateAvoided",0) for x in test))
        times=sorted(r["elapsedMs"] for game in allrows.values() for r in game if r["actions"])
        save(out/"summary.json",dict(cohorts=bycohort,passed=passed,latencyMs={"median":statistics.median(times),
            "p99":times[int(.99*len(times))],"max":max(times)},fixedCutoffs=cutoff))
        for name,d in pins.items():assert sha(ROOT/name)==d,name
        print("Complete. Gate:",passed,flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]))
