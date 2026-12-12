"""Freeze an outcome-blind set of authentic openings and matched complete-policy assignments."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.whole_policy import POLICIES, private_features
from benchmarks.submission_composition.study import read,save,sha

NAME = "sketch5-whole-policy-returns-2026-11-16-v1"
ORIGINS = "results/local-whole-policy-origins-2026-11-16-v1"
ARCHIVE = ROOT/"results/sketch5-private-teacher-2026-11-14-v2"


def register():
    paths = [ROOT/ORIGINS, ROOT/"benchmarks/plans"/(NAME+".json")]
    assert all(not p.exists() for p in paths)
    prior = read(ROOT/"benchmarks/plans/sketch5-teacher-followthrough-2026-11-16-v1.json")
    p = {k:prior[k] for k in ("python","payload","nativePython","rosterPlan","resources","resourceProfile","branchWallSeconds","wallSeconds")}
    p.update(id=NAME,output="results/"+NAME,discovery=ORIGINS,gpus=[],repeats=2,maxSuffixPlies=800,
             bootstrapSeed=191563702,registeredAt=datetime.now(timezone.utc).isoformat(),
             hypothesis="The relative terminal value of two complete strong search policies can be learned from the deciding player's private history. Select Fogitos or Misty Resolve once and let it follow all later observations through termination. Compare with always using each engine against frozen Fogitos.",
             cohort="Only training-archive native selfplay. Distinct eight-ply opening histories in an outcome-independent hash order. Alternate white/black and focal decision plies 12/13 and 24/25. Require that the normal archived game is still in progress there. Assign 64 families to training and 32 to held-out scoring, balanced across the four color/phase cells. One position per opening family, two fresh paired continuation seeds per family. For warmed native histories, restore at the prior decision and force the archived defender move with its real cost. Use the same forced defender action, clocks, restoration, and seed for both focal policies. Historical moves and earlier branches contributed no outcomes to selection or training. The population is conditional on native selfplay openings.",
             model="Private features only: color, elapsed plies, visible square counts and changes, current own and enemy counts, and maximum count and recency of enemy sightings. Standardize on training families with 0.10 scale floor. Ridge regression of paired terminal-point difference (Resolve minus release), penalty 0.25 times training families, unpenalized intercept. Choose Resolve if prediction is positive. Fixed representation, penalty, and threshold. No known opposing team ID or true board enters prediction.",
             gate="Require ordinary-wire parity, exact private prefix, each legal menu, clocks, king-capture/repetition adjudication, no censored/failed games, zero forfeits, hashes and clean process exits. Audit two pilot branches before the rest, count them once. Stop on integrity failure. Score both untouched arms on all held-out families. Precommitted router must use both engines and its paired 95% opening-family bootstrap lower bound must exceed zero against each constant policy separately. Either failure stops this candidate. Passing licenses an independently registered whole-game evaluation vs release, Resolve and a held-out third defender, measuring the cost of maintaining or warming the second engine. No arena change.",
             runner="benchmarks/plan_returns/whole_policy.py")
    pool = []
    for spec in read(ARCHIVE/"protocol.json")["games"]:
        if spec["split"]=="train" and spec["opponent"]=="selfplay":
            order = hashlib.sha256(f"policy-panel-19156/{spec['index']}".encode()).digest()
            pool.append((order,spec["index"]))
    histories, remote, cases = set(), {}, {}
    p["cases"] = cases
    for _,g in sorted(pool):
        i = len(cases)
        focal = ("white","black")[i%2]
        side = ("black","white")[i%2]
        decision_ply = (12,13,24,25)[i%4]
        # The original defender owns the common last historical move.
        ply = decision_ply-1
        src = ARCHIVE / f"game-{g:04d}"
        game = read(src/"referee.json")
        if len(game["moves"])<=decision_ply:
            continue
        opening = tuple(game["moves"][:8])
        if opening in histories:
            continue
        histories.add(opening)
        key = src.name
        d = ROOT/ORIGINS/key
        frames = game["frames"][:decision_ply+1]
        prefix = []
        for k in range(decision_ply):
            color = k%2
            elapsed = frames[k]["clocks"][color]+2.-frames[k+1]["clocks"][color]
            assert elapsed>=0
            prefix.append(dict(move=game["moves"][k],elapsed=elapsed))
        save(d/"prefix.json",prefix[:-1])
        for j,color in enumerate(("white","black")):
            original = read(src/(color+"-private.json"))
            views = original["observations"][:decision_ply+1]
            assert views==[f[color] for f in frames]
            moves = {str(k):prefix[k]["move"] for k in range(j,ply,2)}
            assert all(original["ownMoves"][k]==v for k,v in moves.items())
            save(d/(color+"-private.json"),dict(side=color,ownMoves=moves,observations=views[:-1],clock=frames[ply]["clocks"][j]))
            if color==focal:
                save(d/"decision-private.json",dict(side=focal,observations=views,ownMoves=moves))
                features = private_features(views,color=="white")
            remote[str((src/(color+"-private.json")).relative_to(ROOT))]=sha(src/(color+"-private.json"))
        remote[str((src/"referee.json").relative_to(ROOT))]=sha(src/"referee.json")
        c = dict(index=i,id=key,side=side,focalSide=focal,ply=ply,rootSeconds=prefix[-1]["elapsed"],
                 actions=[prefix[-1]["move"]],split="train" if i<64 else "test",features=features,
                 opening=hashlib.sha256(" ".join(opening).encode()).hexdigest())
        position(p,c)
        cases[str(i)]=c
        if len(cases)==96:
            break
    assert len(cases)==96
    jobs = [dict(parent=i,opponent=policy,action=0,repeat=r,seed=191589001+16*i+4*r)
            for i in range(96) for r in range(2) for policy in POLICIES]
    random.Random(191599901).shuffle(jobs)
    # Pilot both controllers and both seats; all jobs count toward their original cells.
    pilots = [next(j for j in jobs if j["parent"]%2==k and j["opponent"]==POLICIES[k]) for k in range(2)]
    jobs = pilots+[j for j in jobs if j not in pilots]
    p["jobs"] = [dict(**j,index=i) for i,j in enumerate(jobs)]
    p["remoteHashes"] = {**prior["remoteHashes"], **remote}
    extras = [Path(__file__).relative_to(ROOT),Path(p["runner"])]
    names = {k for k in prior["hashes"] if k.startswith(("benchmarks/","scripts/","research/","vendor/"))}
    names.update(str(n) for n in extras)
    names.update(str(f.relative_to(ROOT)) for f in paths[0].rglob("*.json"))
    p["hashes"]={k:sha(ROOT/k) for k in sorted(names)}
    save(paths[1],p)
    print(f"Registered {len(jobs)} matched continuations from {len(cases)} families.")


if __name__=="__main__":
    with compute_slot("register whole-policy private histories"):
        register()
