"""Read the completed matched RC17 screen games on Sketch5; emit JSON to stdout."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median


ARMS = ("candidate", "stock")
COLORS = ("white", "black")
VALUES = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9}


def material(board, color):
    white_balance = sum(VALUES.get(piece.lower(), 0) * (1 if piece.isupper() else -1)
                        for piece in board)
    return white_balance if color == "white" else -white_balance


def square(name):
    return 8 * (int(name[1]) - 1) + ord(name[0]) - ord("a")


def read_game(directory, arm, index, color, row):
    stem = f"{arm}-{index:03d}-{color}"
    raw = (directory / "games" / f"{stem}.json.gz").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row["replaySHA256"]
    game = json.loads(gzip.decompress(raw))
    turns = [json.loads(line) for line in (directory / "metrics" / f"{stem}.candidate.jsonl").read_text().splitlines()]
    frames = game["frames"]
    by_ply = {}
    for turn in turns:
        ply = 2 * (turn["decision"] - 1) + (1 if color == "white" else 2)
        if ply >= len(frames):
            continue
        assert turn["move"] == frames[ply]["move"], (stem, ply)
        by_ply[ply] = turn
    return frames, by_ply


def summarize_numbers(values):
    return {"n": len(values), "mean": sum(values) / len(values), "median": median(values)} if values else {"n": 0}


def exchange(frames, ply, color):
    if ply + 1 >= len(frames):
        return {"ended": 1}
    before, after, reply = frames[ply - 1:ply + 2]
    ours, theirs = after["move"], reply["move"]
    target = square(ours[2:4])
    was_capture = before["board"][target] != "-"
    delta = material(reply["board"], color) - material(before["board"], color)
    return {"sameSquareRecapture": int(was_capture and theirs[2:4] == ours[2:4]),
            "materialLost2": int(delta <= -2),
            "replySourceHidden": int(before[color][square(theirs[:2])] == "?")}


def inspect(root):
    ledger = root / "screen/field/verified.jsonl"
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    matched = {(r["pair"], r["color"], r["arm"]): r for r in rows}
    assert len(rows) == len(matched)
    keys = sorted((i, c) for i, c, a in matched if a == "candidate" and (i, c, "stock") in matched)
    directory = ledger.parent / "v10-rc19"
    groups = defaultdict(list)
    common_compute = defaultdict(list)
    motifs = defaultdict(Counter)
    opponent_replies = defaultdict(Counter)
    openers = defaultdict(Counter)
    material_horizon = defaultdict(list)
    contrasts = []
    matched_points = Counter()
    durable = defaultdict(list)
    opening_pairs = defaultdict(list)
    black_opening_views = defaultdict(Counter)
    for index, color in keys:
        r = {a: matched[index, color, a] for a in ARMS}
        assert len({(v["candidateSeed"], v["opponentSeed"]) for v in r.values()}) == 1
        g = {a: read_game(directory, a, index, color, r[a]) for a in ARMS}
        for a, (frames, turns) in g.items():
            matched_points[a] += r[a]["points"]
            first = 1 if color == "white" else 2
            if color == "black" and len(frames) > 2:
                first_info = hashlib.sha256((frames[0][color]+frames[1][color]).encode()).hexdigest()
                black_opening_views[first_info][a+":"+frames[2]["move"]] += 1
            for ply in range(first, min(len(frames), 17), 2):
                move = frames[ply]["move"]
                openers[a + ":" + color + ":" + str((ply+1)//2)][move] += 1
            balances = [material(frame["board"], color) for frame in frames]
            # Ten consecutive post-ply boards down a minor piece.
            first_deficit = next((k for k in range(1, len(balances)-9)
                                  if max(balances[k:k+10]) <= -3), None)
            if first_deficit is not None:
                durable[a + ":" + color].append([first_deficit, r[a]["points"]])
        cand, stock = [g[a][0] for a in ARMS]
        own_first = 1 if color == "white" else 2
        if min(len(cand),len(stock)) > own_first:
            label = f"{color}:{cand[own_first]['move']} vs {stock[own_first]['move']}"
            opening_pairs[label].append([r["candidate"]["points"], r["stock"]["points"]])
        ply = next((j for j in range(1, min(len(cand), len(stock))) if cand[j]["move"] != stock[j]["move"]), None)
        if ply is None:
            groups["identicalPrefixToEnd"].append([len(cand)-1,r["candidate"]["points"],r["stock"]["points"]])
            continue
        assert all(cand[ply-1][k] == stock[ply-1][k] for k in ("board","white","black"))
        our_move = (ply % 2 == 1) == (color == "white")
        who = "ours" if our_move else "v10"
        group = who + ":" + color
        groups[group].append([ply,r["candidate"]["points"],r["stock"]["points"]])
        search_plies = [p for p,t in g["candidate"][1].items() if p <= ply and p in g["stock"][1]
                        and t.get("decisionSource")==g["stock"][1][p].get("decisionSource")=="search"]
        for key in ("iterations","expansions","searchSeconds","solverPassSeconds","loopSeconds","rootWorlds"):
            for a in ARMS:
                vals = [g[a][1][p][key] for p in search_plies if key in g[a][1][p]]
                if vals:
                    common_compute[key + ":" + a].append(median(vals))
        if not our_move:
            continue
        for a,(frames,_) in g.items():
            motifs[a].update(exchange(frames, ply, color))
            if ply+1 < len(frames):
                opponent_replies[color+":"+a][frames[ply]["move"] + " " + frames[ply+1]["move"]] += 1
        contrasts.append((index,color,ply,cand[ply]["move"],stock[ply]["move"],
                          cand[ply+1]["move"] if ply+1<len(cand) else None,
                          stock[ply+1]["move"] if ply+1<len(stock) else None,
                          r["candidate"]["points"],r["stock"]["points"]))
        for ahead in (1, 7, 15):
            end = ply+ahead
            if end < min(len(cand),len(stock)):
                material_horizon[str(ahead)].append(material(cand[end]["board"],color) - material(stock[end]["board"],color))
    return {
        "verifiedRows": len(rows), "matched": len(keys), "matchedPoints":matched_points,
        "screenDecision":json.loads((root/"screen/decision.json").read_text()) if (root/"screen/decision.json").exists() else None,
        "firstDivergence":{k:{"count":len(v),"medianPly":median(x[0] for x in v),
                              "candidatePoints":sum(x[1] for x in v),"stockPoints":sum(x[2] for x in v),
                              "plyHistogram":dict(sorted(Counter(x[0] for x in v).items()))} for k,v in groups.items()},
        "matchedSearchPerGameMediansThroughDivergence":{k:summarize_numbers(v) for k,v in common_compute.items()},
        "ownFirstDivergenceImmediateReply":motifs,
        "ownFirstDivergenceMaterialAtFixedHorizon":{k:summarize_numbers(v) for k,v in material_horizon.items()},
        "topOpeningMoves":{k:v.most_common(5) for k,v in openers.items()},
        "blackOpeningPrivateViewsAndMoves":black_opening_views,
        "firstMoveOutcomePairs":{k:{"games":len(v),"candidatePoints":sum(x[0] for x in v),
                                     "stockPoints":sum(x[1] for x in v)} for k,v in opening_pairs.items()},
        "topDivergentMovesAndReplies":{k:v.most_common(8) for k,v in opponent_replies.items()},
        "tenPlyDeficit":{k:{"games":len(v),"medianFirstPly":median(x[0] for x in v),
                             "points":sum(x[1] for x in v)} for k,v in durable.items()},
        "divergences":contrasts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study_root", type=Path)
    print(json.dumps(inspect(parser.parse_args().study_root), indent=2))
