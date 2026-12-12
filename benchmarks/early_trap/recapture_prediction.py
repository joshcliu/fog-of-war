"""Validate opponent escape recognition on independent complete game trajectories."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, position_key, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle
from benchmarks.submission_composition.study import read, save, sha

SOURCE = ROOT / "results/sketch5-early-king-trap-2026-11-15-v1/seal.json"
PLAN = ROOT / "benchmarks/plans/sketch5-early-king-trap-2026-11-15-v1.json"
LIB = ROOT / "results/local-private-forcing-attacks-2026-11-15-v1/forcing.so"
OUT = ROOT / "results/local-independent-escape-recognition-2026-11-15-v1"

def inspect(g):
    oracle = AttackOracle(LIB)
    frames = read(ROOT/g["folder"]/"replay.json")["frames"]
    b = FowBoard()
    reps = Counter({position_key(b): 1})
    cases = []
    for i,frame in enumerate(frames[1:]):
        action = b.parse_uci(frame["move"])
        should_be_opponent = b.turn == (g["side"]=="white")
        b.push(action)
        reps[position_key(b)] += 1
        if not should_be_opponent or i+2 >= len(frames):
            continue
        table = oracle.get(b.fen(promoted=True,en_passant="fen"))
        n_safe = sum(rank!="L" for rank in table.values())
        if not 0<n_safe<=len(table)/2:
            continue
        escapes, recapture = set(), set()
        side = b.turn
        for m in fow_moves(b):
            takes = b.is_capture(m) and m.to_square == action.to_square
            b.push(m)
            k = position_key(b)
            reps[k] += 1
            end = outcome(b,reps)
            reps[k] -= 1
            b.pop()
            if not end or end[0] != ("0-1" if side else "1-0"):
                escapes.add(m.uci())
                if takes:
                    recapture.add(m.uci())
        assert n_safe == len(escapes)
        observed = frames[i+2]["move"]
        cases.append(dict(cohort=g["cohort"], game=g["id"], seed=g["seed"], opponent=g["opponent"],
                          ply=i+1, escaped=observed in escapes, recapture=bool(recapture),
                          took=observed in recapture, fraction=len(escapes)/len(table)))
    return cases

def analyze(train, test):
    def bucket(r):
        return "few" if r["fraction"]<=.25 else "more"
    def fitted(rows, feature):
        counts = defaultdict(Counter)
        for r in rows:
            c=counts[feature(r)]
            c["escaped"]+=r["escaped"]
            c["total"]+=1
        return {k: (c["escaped"]+1)/(c["total"]+2) for k,c in counts.items()}
    ordinary = fitted(train,bucket)
    adjusted = fitted(train,lambda r:(bucket(r),r["recapture"]))
    grouped = defaultdict(list)
    total_control = total_adjusted = 0.
    for r in test:
        prior = ordinary.get(bucket(r),.5)
        revised = adjusted.get((bucket(r),r["recapture"]),prior)
        a = (prior-r["escaped"])**2
        b = (revised-r["escaped"])**2
        total_control+=a
        total_adjusted+=b
        grouped[r["seed"]].append(a-b)
    def report(rows):
        summary={}
        for available in (False,True):
            cell=[r for r in rows if r["recapture"]==available]
            summary[str(available)]=dict(turns=len(cell),families=len({r["seed"] for r in cell}),
                escaped=sum(r["escaped"] for r in cell),took=sum(r["took"] for r in cell))
        return summary
    rng=random.Random(121337761)
    clusters=list(grouped.values())
    def mean(s):return sum(map(sum,s))/sum(map(len,s))
    draws=sorted(mean(rng.choices(clusters,k=len(clusters))) for _ in range(5000))
    gain=(total_control-total_adjusted)/len(test)
    held=report(test)
    return dict(train=report(train),test=held,baselineBrier=total_control/len(test),
                revisedBrier=total_adjusted/len(test),improvement=gain,interval=[draws[124],draws[4874]],
                passed=gain>=.01 and draws[124]>0 and all(s["families"]>=8 for s in held.values()))

def main():
    OUT.mkdir(exist_ok=False)
    roster=read(PLAN)
    games=read(SOURCE)["games"]
    inputs={g["folder"]+"/replay.json":roster["remoteHashes"][g["folder"]+"/replay.json"] for g in games}
    save(OUT/"design.json",dict(pins=inputs, source=sha(SOURCE), code=sha(Path(__file__)), library=sha(LIB),
        method="Independent replication of the post hoc countercapture signal. Use all actual opponent responses to previously frozen Fogitos actions in 280 archived games independent of the 28 attack origins. Include positions where 1 to half of legal replies avoid an immediate capture of the moving player's king. Whether a safe reply captures the just-moved attacker is established offline from true state and competition rules. Fit two Laplace-smoothed binary predictors on 139 games: safe-reply share (<=1/4 versus >1/4 to 1/2); same bins plus existence of a safe capture of the just-moved piece. Evaluate all 141 held-out games. Require validation Brier gain at least .01, family-paired 95% lower bound above zero and at least eight held-out seed families per class before a private-board version. These are observational conditional responses, not strength results or a live policy."))
    for path,digest in inputs.items():assert sha(ROOT/path)==digest,path
    with ProcessPoolExecutor(3) as pool:
        rows=[r for result in pool.map(inspect,games,chunksize=2) for r in result]
    save(OUT/"responses.json",rows)
    summary=analyze([r for r in rows if r["cohort"] in roster["discovery"]],
                    [r for r in rows if r["cohort"] in roster["validation"]])
    save(OUT/"summary.json",summary)
    print(summary)

if __name__=="__main__":
    with compute_slot("validate recognizability of defensive replies independently"):
        main()
