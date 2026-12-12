"""Forecast a hidden placement from an exact opening history and audit sealed probabilities."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import mean
import subprocess

import chess
from benchmarks.greek_gift_model.heldout_offer_cases import hypothetical
from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, HERE, PANEL, ROOT, compute_slot, hash_file, read
from benchmarks.greek_gift_model.qualify_opening import save
from benchmarks.opponent_portfolio.frozen_model_fidelity import INVENTORY, MODEL
from benchmarks.public_policy.private_stream import Stream
from benchmarks.public_prior.inference import Prior
from referee import FowBoard, fow_moves

DESIGN = HERE / "trajectory_posterior_protocol.json"
OUT = ROOT / "results" / read(DESIGN)["id"]
FIELD = ROOT / "results/sketch5-v7-compiled-view-field-2026-11-22-v2"
OFFERS = ROOT / "results/local-v7-heldout-offer-likelihood-2026-11-22-v1"
ENUM = OFFERS / "build/enumerate"
BASELINES = ("placement", "path", "legal")


def rank(key):
    return sha256(("trajectory-posterior-v1|" + key).encode()).hexdigest()


def frames_at(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as f:
        return json.load(f)["frames"]


def opening(frames):
    return tuple(f["move"] for f in frames[1:9])


def sources():
    manifest = {r["id"]: r for r in read(DATA / "manifest.json")["games"]}
    original = read(INVENTORY)["games"]
    old_offers = read(OFFERS / "cases.json")["cases"]
    examples = read(PANEL / "Greek-games.json")["games"]
    history = {r["id"]: ROOT / r["path"] for r in original}
    for r in examples + old_offers:
        history[r["id"]] = ROOT / manifest[r["id"]]["path"]
    blocked = {opening(frames_at(p)) for p in set(history.values())}
    pools = defaultdict(list)
    for game in read(DATA / "selection.json"):
        gid = game["id"]
        seat = "black" if game["black"] == "Greek Gift" else "white"
        if gid in history or game[seat + "Version"] != 33:
            continue
        side = "white" if seat == "black" else "black"
        meta = manifest[gid]
        pools["public", side].append((gid, ROOT / meta["path"], meta["sha256"], "Greek Gift v33"))
    for r in read(FIELD / "match-roster.json"):
        if r["arm"] == "off":
            pools["field", r["color"]].append((r["id"], FIELD / "match" / r["id"] / "replay.json.gz", None, r["opponent"]))
    return blocked, {k: iter(sorted(v, key=lambda r: rank(r[0]))) for k, v in pools.items()}


def exact_paths(gid, side, views, own):
    seat = int(side == "black")
    queries = [f"{own.get(i-1, '-')} {views[i]} {int(i >= 8 and i % 2 == seat)}"
               for i in range(1, len(views))]
    run = subprocess.run([ENUM, side], input="\n".join(queries)+"\n", text=True, capture_output=True, check=True)
    paths, sizes = defaultdict(list), {}
    for line in run.stdout.splitlines():
        kind, number, *data = line.split()
        i = int(number)
        if kind == "size":
            sizes[i] = int(data[0])
        else:
            assert kind == "path" and len(data) == i and i % 2 == seat
            paths[i].append(data)
    for i in sorted(paths, key=lambda ply: rank(f"{gid}|{ply}")):
        assert 2 <= len(paths[i]) == sizes[i] <= 24 and max(sizes[j] for j in range(1,i+1)) <= 4096
        hs = [r for path in paths[i] if (r := hypothetical(path, side, views, [(180.,180.)] * (i+1))) is not None]
        if len({r["placement"] for r in hs}) >= 2:
            return i, hs


def posterior(histories, side, policy):
    masses = {name: Counter() for name in ("model", *BASELINES)}
    for h in histories:
        stream = Stream("black" if side == "white" else "white")
        model_mass, legal_mass = 1., 1.
        for turn in h["turns"]:
            feature = None
            for view in turn["views"]:
                assert feature is None
                feature = stream.observe(view, 180.)
            assert feature["legal"] == turn["legal"]
            action = turn["action"]
            uniform = 1 / len(feature["legal"])
            p = policy(json.dumps(feature, sort_keys=True))[action]
            model_mass *= .5 * (p + uniform)
            legal_mass *= uniform
            stream.record(action)
        diagram = h["placement"]
        masses["placement"][diagram] = 1
        masses["path"][diagram] += 1
        masses["legal"][diagram] += legal_mass
        masses["model"][diagram] += model_mass
    return {k: {b: v/sum(m.values()) for b,v in m.items()} for k,m in masses.items()}


def predict():
    pins = read(OFFERS / "cases.json")
    assert hash_file(ENUM) == pins["binary"] and hash_file(HERE/"offer_paths.cpp") == pins["kernel"]
    trained = Prior(MODEL)
    @lru_cache(maxsize=4096)
    def policy(key):
        return trained(json.loads(key))
    blocked, pools = sources()
    excluded = Counter()
    rows = []
    for _ in range(12):
        for (panel, side), candidates in sorted(pools.items()):
            for gid, path, expected_hash, opponent in candidates:
                frames = frames_at(path)
                line = opening(frames)
                if len(frames) < 10 or line in blocked:
                    excluded["shortOrRepeatedOpening"] += 1
                    continue
                end = min(20, len(frames)-2)
                views = [f[side] for f in frames[:end+1]]
                own = {i: frames[i+1]["move"] for i in range(int(side=="black"),end,2)}
                case = exact_paths(gid, side, views, own)
                if not case:
                    excluded["noSmallAmbiguousBelief"] += 1
                    continue
                ply, histories = case
                digest = hash_file(path)
                assert not expected_hash or expected_hash == digest
                rows.append(dict(id=gid, panel=panel, side=side, opponent=opponent, ply=ply,
                                 opening=line, input=rank(json.dumps([views[:ply+1], [own.get(i) for i in range(ply)]])),
                                 view=views[ply], path=str(path.relative_to(ROOT)), sha=digest, histories=len(histories),
                                 mass=posterior(histories, side, policy)))
                blocked.add(line)
                break
    save(OUT/"predictions.json", dict(rows=rows,excluded=excluded,source=hash_file(Path(__file__)),
        protocol=hash_file(DESIGN), model=hash_file(MODEL), inventory=hash_file(INVENTORY), binary=pins["binary"]))


def grade(row):
    file = ROOT / row["path"]
    assert hash_file(file) == row["sha"]
    frames = frames_at(file)
    board = FowBoard()
    for f in frames[1:row["ply"]+1]:
        move = chess.Move.from_uci(f["move"])
        assert move in fow_moves(board)
        board.push(move)
    truth = board.board_fen()
    worlds = {w: chess.BaseBoard(w) for w in row["mass"]["model"]}
    squares = [s for s in chess.SQUARES if row["view"][s] == "?"]
    color = row["side"] == "black"
    king = board.king(color)
    score = {}
    for k, m in row["mass"].items():
        assert set(m) == set(worlds) and math.isclose(sum(m.values()),1.)
        hidden = mean(math.log(sum(p for w,p in m.items() if worlds[w].piece_at(s)==board.piece_at(s))) for s in squares) if truth in m else None
        score[k] = dict(logMass=math.log(m[truth]) if truth in m else None,hiddenSquares=hidden,
                        king=math.log(sum(p for w,p in m.items() if worlds[w].king(color)==king))
                        if truth in m and len({b.king(color) for b in worlds.values()})>1 else None)
    return dict(id=row["id"],side=row["side"],opponent=row["opponent"],truth=truth,scores=score)


def report(rows):
    rng = random.Random(2475311022)
    differences = {}
    sides = [[r for r in rows if r["side"] == side] for side in ("white","black")]
    valid = all(r["scores"]["model"]["logMass"] is not None for r in rows)
    result = dict(games=len(rows), colors=list(map(len,sides)), truthPresent=valid, qualifies=False)
    if not valid or not all(sides):
        return result
    indices = [[rng.randrange(len(group)) for group in sides for _ in group] for _ in range(4000)]
    for base in BASELINES:
        strata = [[r["scores"]["model"]["logMass"] - r["scores"][base]["logMass"] for r in group] for group in sides]
        pool = strata[0]+strata[1]
        boot = sorted(mean(strata[int(i>=len(strata[0]))][j] for i,j in enumerate(draw)) for draw in indices)
        differences[base] = dict(gain=mean(pool),low=boot[99],high=boot[3899])
    marginals = {}
    for metric in ("king","hiddenSquares"):
        sample = [r["scores"] for r in rows if r["scores"]["model"][metric] is not None]
        marginals[metric] = dict(n=len(sample),gain=mean(s["model"][metric]-s["placement"][metric] for s in sample) if sample else None)
    return dict(result, differences=differences,marginals=marginals,qualifies=len(rows)>=12 and min(map(len,sides))>=4
                and all(v["gain"]>=.10 and v["low"]>0 for v in differences.values()) and (marginals["king"]["gain"] or 0)>=0)


if __name__ == "__main__":
    with compute_slot("Score sealed field-policy trajectory posteriors on independent openings"):
        OUT.mkdir(exist_ok=True)
        if not (OUT/"predictions.json").exists():
            predict()
        data = read(OUT/"predictions.json")
        assert data["source"]==hash_file(Path(__file__)) and data["protocol"]==hash_file(DESIGN)
        scored = [(r["panel"],grade(r)) for r in data["rows"]]
        panels = {panel: report([r for p,r in scored if p==panel]) for panel in ("field","public")}
        result = dict(panels=panels,advance=all(p["qualifies"] for p in panels.values()),records=scored,
                      predictions=hash_file(OUT/"predictions.json"))
        save(OUT/"result.json",result)
        print(json.dumps(panels,indent=2))
