"""Train against matched choices before scoring on two hidden worlds per private history."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json
import sys

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.full_belief.twin_ranker import history_key
from benchmarks.submission_composition.study import read, save, sha
from research.paired_consequences import ConsequencePolicy, LineModel, PrivateLines

PLAN = Path(__file__).with_name("paired_ray_consequences.json")


def opening(moves):
    return sha256(" ".join(s["move"] for s in moves[:8]).encode()).hexdigest()


def targets(board, move):
    """Label via the referee position and python-chess attacks on the child."""
    side = board.turn
    stationary = board.occupied_co[side] & (board.kings | board.rooks | board.queens)
    after = board.copy(stack=False)
    after.push(move)
    if after.king(not side) is None:
        return set()
    stationary &= after.occupied_co[side] & (after.kings | after.rooks | after.queens)
    enemy_sliders = after.bishops | after.rooks | after.queens
    vacated = chess.BB_SQUARES[move.from_square]
    return {t for t in chess.scan_forward(stationary)
            if any(chess.between(t, attacker) & vacated for attacker in
                   chess.scan_forward(after.attackers_mask(not side,t) & enemy_sliders))}


def selected_cases(p):
    twins = read(ROOT/p["twins"])
    twin_origins = list(twins["cases"].values())
    held_seeds = {c["originSeed"] for c in twin_origins}
    held_openings = {c["opening"] for c in twin_origins}
    held_keys = {history_key(read(ROOT/twins["discovery"]/c["id"]/(c["side"]+"-private.json")))
                 for c in twin_origins}
    assert len(held_seeds)==len(held_keys)==len(held_openings)==32
    dev = ROOT/"results/local-middlegame-exchange-transfer-2026-11-16-v1/origin-020/prefix.json"
    held_openings.add(opening(read(dev)))
    short = ROOT/p["train"]/"short-returns.json"
    assert sha(short)==read(short.with_name("review.json"))["labels"]
    sets = read(short)
    counts, cases, plans = Counter(), [], {}
    pins = {str(short.relative_to(ROOT)):sha(short),str(dev.relative_to(ROOT)):sha(dev)}
    for c in sets["fit"]+sets["test"]:
        tag = c["cohort"]
        if tag not in plans:
            path = ROOT/"results"/tag/"protocol.json"
            plans[tag] = read(path)
            pins[str(path.relative_to(ROOT))]=sha(path)
        protocol = plans[tag]
        src = next(x for x in protocol["cases"].values() if x["id"]==c["id"])
        folder = ROOT/protocol["discovery"]/c["id"]
        path = folder/(src["side"]+"-private.json")
        private = read(path)
        prefix = read(folder/"prefix.json")
        assert opening(prefix)==c["opening"]
        if (src["originSeed"] in held_seeds or c["opening"] in held_openings
                or history_key(private) in held_keys or len(prefix)<8):
            counts["excludedOrigins"]+=1
            continue
        for f in (path, folder/"prefix.json"):
            pins[str(f.relative_to(ROOT))]=sha(f)
        cases.append((c,src,private,prefix))
    return twins, cases, counts, pins


def fit_lines(cases):
    X,Y = [], []
    seen, counts = set(), Counter()
    for c,src,private,prefix in cases:
        board = FowBoard()
        views = private["observations"]
        side = src["side"]=="white"
        for t,step in enumerate(prefix):
            # Sample alternating phases of the same player's turns across openings.
            if (8<=t<=len(prefix)-8 and board.turn==side and
                    t%4==(int(c["opening"][:2],16)%2)*2+int(not side)):
                h=(side, tuple(views[:t+1]), tuple((i,private["ownMoves"][str(i)]) for i in range(int(not side),t,2)))
                if h not in seen:
                    seen.add(h)
                    assert observation(board,side)==views[t]
                    private_lines=PrivateLines(views[:t+1],side)
                    for move in fow_moves(board):
                        labels=targets(board,move)
                        rays=private_lines.rays(move.uci())
                        assert labels.issubset(r.target for r in rays)
                        counts["legalActions"]+=1
                        for ray in rays:
                            if ray.certain:
                                assert ray.target in labels
                                counts["certainPositive"]+=1
                            else:
                                X.append(ray.x)
                                Y.append(float(ray.target in labels))
            board.push_uci(step["move"])
    x,y=np.array(X),np.array(Y)
    assert 0<y.sum()<len(y)
    mean=x.mean(axis=0)
    scale=x.std(axis=0).clip(.1)
    z=np.column_stack([np.ones(len(y)),(x-mean)/scale])
    beta=np.zeros(z.shape[1])
    beta[0]=np.log(y.mean()/(1-y.mean()))
    penalty=.01*np.eye(len(beta));penalty[0,0]=0
    for _ in range(32):
        prob=1/(1+np.exp(-np.clip(z@beta,-35,35)))
        grad=z.T@(prob-y)/len(y)+penalty@beta
        hessian=(z.T*(prob*(1-prob)))@z/len(y)+penalty
        update=np.linalg.solve(hessian,grad)
        beta-=update
        if np.max(np.abs(update))<1e-8:
            break
    counts.update(dict(positions=len(seen),uncertainRays=len(y),positive=int(y.sum())))
    return dict(mean=mean.tolist(),scale=scale.tolist(),weight=beta[1:].tolist(),
                intercept=float(beta[0]),uncertainBaseRate=float(y.mean())),counts


def ridge(entries,short,dimensions):
    use=[r for r in entries if r[short] is not None]
    keys=[r[3] for r in use]
    pairs=Counter(keys)
    origins=Counter(key[0] for key in pairs)
    weights=np.array([1/(len(origins)*origins[key[0]]*pairs[key]) for key in keys])
    x=np.stack([r[0][:dimensions] for r in use])
    y=np.array([r[short] for r in use])
    scale=np.sqrt(weights@(x*x)).clip(.10)
    z=x/scale
    beta=np.linalg.solve((z.T*weights)@z+.10*np.eye(dimensions),z.T@(weights*y))
    return (beta/scale).tolist(),len(y)


def fit_heads(cases,line):
    entries=[]
    for c,src,private,_ in cases:
        actor=PrivateLines(private["observations"],src["side"]=="white")
        x={a:line.action(actor,a) for a in c["actions"]}
        rows={(r["move"],r["op"],r["repeat"]):r for r in c["rows"]}
        assert len(rows)==len(c["rows"])
        reps=sorted({(op,n) for _,op,n in rows})
        for a,b in combinations(sorted(x),2):
            points, future = [],[]
            for op,n in reps:
                u,v=rows[a,op,n],rows[b,op,n]
                points.append(u["points"]-v["points"])
                if all(r["source"] in ("current search","terminal") for r in (u,v)):
                    future.append((u["x"][0]-v["x"][0])/2)
            entries.append((x[a]-x[b],np.mean(points),np.mean(future) if future else None,
                            (c["opening"],c["cohort"],c["id"])))
    size=len(entries[0][0])
    fits = {k:ridge(entries,col,d) for k,col,d in (
        ("direct",1,size-3),("terminalRays",1,size),("futureRays",2,size))}
    return {k:v for k,(v,n) in fits.items()}, {k:n for k,(v,n) in fits.items()}


def twin_inputs(twins, family):
    c=twins["cases"][str(2*family)]
    other=twins["cases"][str(2*family+1)]
    discovery=ROOT/twins["discovery"]
    private=read(discovery/c["id"]/(c["side"]+"-private.json"))
    assert private==read(discovery/other["id"]/(other["side"]+"-private.json"))
    assert c["actions"]==other["actions"] and c["native"]==c["actions"][0]
    selected=read(discovery/"selection.json")[family]
    source=read(ROOT/"benchmarks/plans"/(selected["study"]+".json"))
    folder=ROOT/source["output"]/f"branch-{selected['branches'][0]:04d}"/c["side"]
    packet=next(p for k,p in packets(folder) if k=="output" and "row" in p)
    assert packet["ply"]==c["ply"] and packet["observation"]==private["observations"][-1]
    assert set(c["actions"])<=set(packet["legal"])
    return c, private, packet, folder/"private-rpc.jsonl"


def train():
    p=read(PLAN); out=ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    twins,cases,counts,pins=selected_cases(p)
    state,line_fit=fit_lines(cases)
    heads,head_fit=fit_heads(cases,LineModel(state))
    weights=dict(line=state,heads=heads,switchMargin=.04)
    save(out/"model.json",weights)
    policy=ConsequencePolicy(read(out/"model.json"))
    choices=[]
    for f in range(32):
        c,private,packet,path=twin_inputs(twins,f)
        moves,values=policy.choose(private["observations"],c["side"]=="white",c["native"],c["actions"])
        choices.append(dict(family=f,opening=c["opening"],actions=c["actions"],moves=moves,values=values))
        pins[str(path.relative_to(ROOT))]=sha(path)
    for path in (Path(__file__).resolve(), PLAN, ROOT/p["twins"],ROOT/p["supplement"],
                 ROOT/"research/paired_consequences.py",ROOT/"research/future_search_value.py",
                 ROOT/"research/private_opponent_style.py",ROOT/"vendor/mit-starter/referee.py"):
        pins[str(path.relative_to(ROOT))]=sha(path)
    save(out/"choices.json",choices)
    save(out/"pins.json",pins)
    receipt=dict(origins=len(cases),openings=len({c["opening"] for c,*_ in cases}),exclusions=counts,
                 rays=line_fit,pairs=head_fit,weights=sha(out/"model.json"),choices=sha(out/"choices.json"),
                 pins=sha(out/"pins.json"))
    save(out/"seal.json",receipt)
    print(json.dumps(receipt))


if __name__=="__main__":
    with compute_slot("Fit and seal private paired action and opened-line models"):
        train()
