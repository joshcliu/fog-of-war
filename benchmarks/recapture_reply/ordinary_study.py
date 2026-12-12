"""Survey first normal-search material rescues in the frozen arena payload."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle, label
from benchmarks.recapture_reply.ordinary import Bound, select
from benchmarks.recapture_reply.policy import captured_square, costs, moved_squares
from benchmarks.recapture_reply.qualify import qualify
from benchmarks.submission_composition.study import read,save,sha

def one(task):
    game, trace, group, library, attacklib = task
    bound = Bound(library)
    forcing = AttackOracle(attacklib)
    stats = Counter()
    timing = []
    for row in map(json.loads, (ROOT/game["folder"]/trace).open()):
        start = perf_counter()
        status,choice = select(row,bound,forcing,start+.100)
        elapsed = perf_counter()-start
        stats[status] += 1
        timing.append(elapsed)
        if choice:
            choice["elapsed"]=elapsed
            return dict(game=game,group=group,selection=choice,stats=stats,timing=timing)
    return dict(game=game,group=group,selection=None,stats=stats,timing=timing)

def examine(r):
    c,g = r["selection"],r["game"]
    b = FowBoard()
    reps = Counter({position_key(b):1})
    replay = read(ROOT/g["folder"]/"replay.json")
    frames = replay["frames"]
    for f in frames[1:c["ply"]+1]:
        b.push_uci(f["move"])
        reps[position_key(b)] += 1
    assert (g["side"]=="white")==b.turn and observation(b,b.turn)==frames[c["ply"]][g["side"]]
    a,z = c["actions"]
    assert frames[c["ply"]+1]["move"]==a and {a,z}<={m.uci() for m in fow_moves(b)}
    fen = b.fen(promoted=True,en_passant="fen")
    debts = [costs([fen],m)["sumPawns"] for m in (a,z)]
    labels = [label(b,m,reps) for m in (a,z)]
    mover = b.turn
    move = b.parse_uci(a)
    targets = moved_squares(b,move)
    b.push(move)
    recaptured = False
    reply = None
    if len(frames)>c["ply"]+2:
        reply=frames[c["ply"]+2]["move"]
        recaptured=captured_square(b,b.parse_uci(reply)) in targets
    points = .5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==mover)
    return dict(game=g,ply=c["ply"],group=r["group"],actions=c["actions"],debts=debts,labels=labels,
                nativePoints=points,playedReply=reply,opponentCapturedMovedPiece=recaptured)

def main(path):
    p=read(path)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    for name,d in p["pins"].items():
        assert sha(ROOT/name)==d,name
    lib=out/"exposure.so"
    command=["c++","-std=c++17","-O3","-fPIC","-shared","benchmarks/recapture_reply/exposure.cpp","-o",str(lib)]
    subprocess.run(command,cwd=ROOT,check=True)
    bound=Bound(lib)
    parity=qualify()
    prior=read(ROOT/p["parity"])
    count=0
    for sample in prior["samples"]:
        b=FowBoard(sample["fen"])
        for m in fow_moves(b):
            fen=sample["fen"]
            direct=costs([fen],m.uci())["beforeCountercapture"]
            assert bound.get([fen],m.uci())>=direct,(fen,m,direct)
            count+=1
    save(out/"build.json",dict(command=command,binary=sha(lib),checkedActions=count,fixtures=parity))
    tasks=[]
    for r in read(ROOT/p["first"]):
        tasks.append((r["game"],"opponent.jsonl","population",lib,ROOT/p["oracle"]))
    groups=read(ROOT/p["secondDesign"])["groups"]
    for r in read(ROOT/p["second"]):
        group=next("archive"+str(i) for i,cohorts in enumerate(groups,1) if r["game"]["cohort"] in cohorts)
        tasks.append((r["game"],"candidate.jsonl",group,lib,ROOT/p["oracle"]))
    with ProcessPoolExecutor(p["workers"]) as pool:
        records=list(pool.map(one,tasks,chunksize=2))
    elapsed=sorted(t for r in records for t in r.pop("timing"))
    save(out/"private.json",records)
    factual=[examine(r) for r in records if r["selection"]]
    save(out/"actual.json",factual)
    summaries={}
    for group in ("population","archive1","archive2"):
        cell=[r for r in factual if r["group"]==group]
        states=Counter()
        for r in records:
            if r["group"]==group:states.update(r["stats"])
        summaries[group]=dict(games=sum(r["group"]==group for r in records),states=states,offers=len(cell),
            families=len({r["game"]["seed"] for r in cell}),
            improved=sum(r["debts"][0]>r["debts"][1] for r in cell),
            worse=sum(r["debts"][0]<r["debts"][1] for r in cell),
            forcedWinsLost=sum(r["labels"][0]=="W" and r["labels"][1]!="W" for r in cell),
            newKingLosses=sum(r["labels"][0]!="L" and r["labels"][1]=="L" for r in cell),
            originalTaken=sum(r["opponentCapturedMovedPiece"] for r in cell),
            relevantDrawsOrLosses=sum(r["debts"][0]>r["debts"][1] and r["nativePoints"]<1 for r in cell))
    gate=(all(v["families"]>=4 and v["improved"]>v["worse"] and not v["forcedWinsLost"] and not v["newKingLosses"]
              for v in summaries.values()) and len({r["game"]["seed"] for r in factual})>=16
          and sum(v["relevantDrawsOrLosses"] for v in summaries.values())>=4)
    result=dict(gate=gate,summaries=summaries,examined=len(elapsed),p99Seconds=elapsed[int(.99*len(elapsed))],
                maximumSeconds=max(elapsed))
    save(out/"summary.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("measure normal-move material losses on private fog positions"):
        main(Path(sys.argv[1]))
