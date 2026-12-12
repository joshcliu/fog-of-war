"""Learn a shared distribution on v5's roots from their consequences for all legal moves."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("tactical_mass_design.json")
ALPHA = 0.25
RIDGE = 0.04
FEATURES = ["exposed", "kingMovesExposed", "otherMovesExposed", "signatureLogFrequency",
            "recentEnemyAgreement", "recentEmptyAgreement", "pawnProximity", "knightProximity",
            "bishopProximity", "rookProximity", "queenProximity", "enemyKingProximity"]


def roster(index, extra):
    base = read(index)
    for g in base:
        g["log"], = [p for p in g["pins"] if p.endswith(".jsonl")]
    extra_pins = read(extra)
    extra_rows = []
    for replay in sorted(p for p in extra_pins if p.endswith("/replay.json")):
        game = Path(replay).parent
        spec = read(ROOT / game / "spec.json")
        frames = read(ROOT / replay)["frames"]
        extra_rows.append(dict(game=str(game), side="black" if spec["color"] == "white" else "white",
                               opening=" ".join(f["move"] for f in frames[1:9]), seed=spec["seed"],
                               log=str(game/"opponent.jsonl"), split="transfer", style=game.parts[1],
                               pins={str(game/name):extra_pins[str(game/name)] for name in
                                     ("replay.json","spec.json","opponent.jsonl","opponent.launch.json")}))
    test = [g for g in base if g["split"] == "test"]
    def overlaps(candidates, held):
        seeds = {g["seed"] for g in held}
        openings = {g["opening"] for g in held}
        dropped = {g["seed"] for g in candidates if g["seed"] in seeds or g["opening"] in openings}
        return [g for g in candidates if g["seed"] not in dropped]
    transfer = overlaps(extra_rows, test)
    train = overlaps([g for g in base if g["split"] == "train"], test+transfer)
    return train + test + transfer


def exposed(board, actions):
    out = []
    mover = board.turn
    for action in actions:
        board.push(action)
        fatal = board.king(not mover) is not None and board.is_attacked_by(not mover, board.king(mover))
        out.append(fatal)
        board.pop()
    return np.array(out, dtype=bool)


def private_features(views, side, roots, actions):
    """Only the player's private views, hypothetical boards, and recorded legal menu enter."""
    hidden = [s for s,c in enumerate(views[-1]) if c == "?"]
    memory = []
    for s in hidden:
        for age,view in enumerate(reversed(views[:-1][-24:]),1):
            last = view[s]
            if last != "?":
                if last == "-" or last.isupper() != side:
                    memory.append((s,last,2.0**(-age/6)))
                break
    risk, extra = [], []
    memo = {}
    for fen in roots:
        if fen not in memo:
            board = FowBoard(fen)
            assert board.turn == side
            if set(actions) != set(fow_moves(board)):
                return None
            pieces = board.piece_map()
            # A valid root must agree on the contents of every square our bot sees.
            for s,char in enumerate(views[-1]):
                if char != "?":
                    assert (pieces[s].symbol() if s in pieces else "-") == char
            king = board.king(side)
            risk_vector = exposed(board, actions)
            agreements = [sum(weight for s,last,weight in memory
                              if (last == "-") == empty and (pieces[s].symbol() if s in pieces else "-") == last)
                          for empty in (False, True)]
            distances = [max((1-chess.square_distance(king,s)/7 for s in hidden
                              if s in pieces and pieces[s].color != side and pieces[s].piece_type == role),
                             default=0.) for role in range(1,7)]
            memo[fen] = (risk_vector, agreements+distances)
        r, e = memo[fen]
        risk.append(r)
        extra.append(e)
    risk = np.stack(risk)
    king_actions = np.array([a.from_square == king for a in actions])
    def rate(mask):
        return risk[:,mask].mean(1) if mask.any() else np.zeros(len(roots))
    keys = [r.tobytes() for r in risk]
    counts = Counter(keys)
    features = np.column_stack([risk.mean(1), rate(king_actions), rate(~king_actions),
                                [np.log(counts[k]/len(roots)) for k in keys], extra])
    signatures = np.array([1/counts[k]/len(counts) for k in keys])
    return features, risk, signatures


def extract(g):
    for filename, expected in g["pins"].items():
        assert sha(ROOT/filename) == expected, filename
    launch = Path(g["log"]).with_suffix(".launch.json")
    assert read(ROOT/launch)["candidate"] == "Fogitos v5 — combined correctness repair"
    frames = read(ROOT/g["game"]/"replay.json")["frames"]
    assert g["opening"] == " ".join(f["move"] for f in frames[1:9])
    side = g["side"] == "white"
    views = [f[g["side"]] for f in frames]
    logs = {r["ply"]:r for r in map(json.loads,(ROOT/g["log"]).read_text().splitlines())}
    positions, skip = [], Counter()
    truth = FowBoard()
    for ply,frame in enumerate(frames[:-1]):
        selected = 12 <= ply <= 120 and ply % 12 == int(not side)
        if selected:
            row = logs[ply]
            assert row["move"] == frames[ply+1]["move"]
            guard = row.get("kingGuard") or {}
            counts = guard.get("counts") or {}
            roots = row["roots"]
            if not guard.get("completed") or not counts or len(roots) < 2:
                skip["noCompleteGuardOrInsufficientRoots"] += 1
            elif any(n != guard["worlds"] for n,_ in counts.values()):
                skip["partialGuardSupport"] += 1
            else:
                moves = sorted(counts)
                actions = [chess.Move.from_uci(m) for m in moves]
                info = private_features(views[:ply+1],side,roots,actions)
                if info is None:
                    skip["rootMenuDisagreement"] += 1
                else:
                    features,risk,sig = info
                    assert set(actions) == set(fow_moves(truth))
                    assert row["move"] in moves
                    positions.append(dict(ply=ply, x=features, risk=risk, sig=sig,
                                          guard=np.array([counts[m][1]/counts[m][0] for m in moves]),
                                          truth=exposed(truth,actions), chosen=moves.index(row["move"])))
        truth.push_uci(frames[ply+1]["move"])
        if ply >= 120:
            break
    return dict(game=g["game"],seed=g["seed"],opening=g["opening"],style=g["style"],
                rows=positions,skip=dict(skip))


def fit(games):
    rows = [r for g in games for r in g["rows"]]
    assert rows
    width = max(len(r["x"]) for r in rows)
    shape = (len(rows),width)
    x = np.zeros(shape+(len(FEATURES),))
    target = np.zeros(shape)
    present = np.zeros(shape,dtype=bool)
    for i,r in enumerate(rows):
        n = len(r["x"])
        x[i,:n] = r["x"]-r["x"].mean(0)
        present[i,:n] = True
        distance = np.count_nonzero(r["risk"] != r["truth"],axis=1)
        near = distance == distance.min()
        target[i,:n] = near/near.sum()
    scale = np.maximum(0.1,x[present].std(0))
    x /= scale
    weights = np.zeros(len(FEATURES))
    for _ in range(45):
        logits = np.where(present, x@weights, -np.inf)
        pr = np.exp(logits-logits.max(1,keepdims=True))
        pr /= pr.sum(1,keepdims=True)
        grad = np.einsum("ij,ijk->k",pr-target,x)/len(rows) + RIDGE*weights
        if np.max(abs(grad)) < 1e-7:
            break
        centered = x - np.einsum("ij,ijk->ik",pr,x)[:,None,:]
        hess = np.einsum("ij,ijk,ijl->kl",pr,centered,centered,optimize=True)/len(rows)
        weights -= np.linalg.solve(hess+RIDGE*np.eye(len(weights)),grad)
    assert np.max(abs(grad)) < 1e-6 and np.isfinite(weights).all()
    return dict(features=FEATURES,scale=scale.tolist(),weights=weights.tolist(),uniformFraction=ALPHA,
                rows=len(rows),gradient=float(np.max(abs(grad))))


def forecasts(r,model):
    risks = r["risk"]
    logit = (r["x"]/model["scale"]) @ model["weights"]
    w = np.exp(logit-logit.max())
    w = (1-ALPHA)*w/w.sum() + ALPHA/len(w)
    return dict(uniform=risks.mean(0),signature=r["sig"]@risks,native=r["guard"],learned=w@risks), 1/(w@w)


def score_game(g,model):
    subset = defaultdict(lambda: defaultdict(list))
    audit = Counter()
    examples = []
    for r in g["rows"]:
        pred,ess = forecasts(r,model)
        y = r["truth"]
        risks = r["risk"]
        amb = risks.any(0) & ~risks.all(0)
        exact = np.all(risks==y,axis=1).any()
        audit.update(turns=1,actions=len(y),actualExposures=int(y.sum()),ambiguousActions=int(amb.sum()),
                     allRootsAgree=int(not amb.any()),unrepresentedSignatures=int(not exact),
                     nativeChosenFatal=int(y[r["chosen"]]))
        for mask,selector in (("all",np.ones(len(y),bool)),("disagreement",amb),
                              ("chosen",np.arange(len(y))==r["chosen"])):
            if selector.any():
                for name,v in pred.items():
                    subset[mask][name].extend(((v[selector]-y[selector])**2).tolist())
        examples.append(dict(ply=r["ply"],ess=float(ess),roots=len(risks),exact=bool(exact),
                             chosenFatal=bool(y[r["chosen"]]),chosenProb={k:float(v[r["chosen"]]) for k,v in pred.items()}))
    return {**{k:v for k,v in g.items() if k != "rows"}, "audit":dict(audit),"examples":examples,
            "scores":{mask:{k:float(np.mean(v)) for k,v in by.items()} for mask,by in subset.items()}}


def families(games):
    groups = []
    for i,g in enumerate(games):
        keys = {("s",g["seed"]),("o",g["opening"])}
        indices = [i]
        for k in reversed(range(len(groups))):
            ids, members = groups[k]
            if keys & ids:
                keys |= ids
                indices.extend(members)
                groups.pop(k)
        groups.append((keys,indices))
    return [members for _,members in groups]


def summarize(games,seed):
    totals = sum((Counter(g["audit"]) for g in games), Counter())
    skips = sum((Counter(g["skip"]) for g in games), Counter())
    summary = {}
    for group in ("all","disagreement","chosen"):
        values = []
        for family in families(games):
            valid = [games[i]["scores"][group] for i in family if group in games[i]["scores"]]
            if valid:
                values.append([np.mean([row[k] for row in valid]) for k in ("uniform","signature","native","learned")])
        if not values:
            summary[group] = None
            continue
        v = np.array(values)
        delta = v[:,0]-v[:,3]
        boot = np.random.default_rng(seed).choice(delta,(10000,len(v))).mean(1)
        summary[group] = dict(families=len(v),means=dict(zip(("uniform","signature","native","learned"),v.mean(0).tolist())),
                              improvement95=np.quantile(boot,[.025,.975]).tolist())
    ess = [r["ess"]/r["roots"] for g in games for r in g["examples"]]
    return dict(games=len(games),audit=dict(totals),skipped=dict(skips),scores=summary,
                medianEffectiveFraction=float(np.median(ess)) if ess else None)


def main(plan):
    out = ROOT/plan["output"]
    with compute_slot(plan["id"]):
        for f,h in plan["hashes"].items():
            assert sha(ROOT/f)==h,f
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        try:
            design = read(DESIGN)
            games = roster(ROOT/plan["index"], ROOT/plan["additional"])
            assert all({g["game"] for g in games if g["split"]==s} for s in ("train","test","transfer"))
            save(out/"roster.json",games)
            workers = min(24,len(os.sched_getaffinity(0))) if hasattr(os,"sched_getaffinity") else 4
            save(out/"allocation.json",dict(workers=workers,cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else [],
                                           load=os.getloadavg(),gpus=0))
            start = time.monotonic()
            with ProcessPoolExecutor(max_workers=workers) as pool:
                groups = {s:[g for g in games if g["split"]==s] for s in ("train","test","transfer")}
                print("enrollment", {k:len(v) for k,v in groups.items()},flush=True)
                train = list(pool.map(extract,groups["train"]))
                model = fit(train)
                save(out/"model.json",model)
                save(out/"train-counts.json",[dict(game=g["game"],rows=len(g["rows"]),skip=g["skip"]) for g in train])
                print("model sealed",sha(out/"model.json"),flush=True)
                results = {}
                for panel in ("test","transfer"):
                    scored = [score_game(g,model) for g in pool.map(extract,groups[panel])]
                    save(out/(panel+"-scores.json"),scored)
                    results[panel] = summarize(scored,design["bootstrapSeed"])
            def passed(r):
                overall = r["scores"]["all"]
                ambiguous = r["scores"]["disagreement"]
                return bool(overall and ambiguous and overall["improvement95"][0]>0
                            and overall["means"]["learned"]<overall["means"]["signature"]
                            and ambiguous["means"]["learned"]<ambiguous["means"]["native"])
            save(out/"review.json",dict(passed=all(passed(r) for r in results.values()),panels=results,
                                        seconds=time.monotonic()-start,model=sha(out/"model.json"),strengthGames=0))
            print("closed",read(out/"review.json")["passed"],flush=True)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    main(read(sys.argv[1]))
