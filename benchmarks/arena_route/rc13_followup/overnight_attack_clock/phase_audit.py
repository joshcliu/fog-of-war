"""Audit how often paired variants build a sustained early lead or change the final result."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import statistics


V10, V9, V8 = "v10-rc19", "v9-rc3", "v8-rc2"
COLORS = ("white", "black")
PANELS = {
    "rc13-second-visit-20261130-v1": (("rc13", "priced"), {V10: 12, V9: 12}),
    "rc13-all-turn-clock-20261130-v1": (("stock", "plus"), {V10: 12, V9: 12}),
    "rc13-overnight-attack-clock-20261130-v1": (("stock", "clock", "adaptive", "both"),
                                                 {V10: 24, V9: 12, V8: 12}),
}
PIECES = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9, "k": 0}
POINTS = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}
OUTCOME = {1: "W", 0.5: "D", 0: "L"}


def difference(board, color):
    if len(board) != 64 or board.count("K") != 1 or board.count("k") != 1:
        raise ValueError("Invalid nonterminal board")
    white = sum(PIECES[p.lower()] * (1 if p.isupper() else -1) for p in board if p != "-")
    return white if color == "white" else -white


def load_game(path, arm, opponent, pair, color):
    row = json.loads(path.read_text())
    if ((row["arm"], row["pair"], row["color"]) != (arm, pair, color)
            or row["infra"] or row["failedSide"] is not None):
        raise ValueError(("Invalid ledger", path))
    raw = path.with_name(path.name.replace(".row.json", ".json.gz")).read_bytes()
    game = json.loads(gzip.decompress(raw))
    other = "black" if color == "white" else "white"
    score = POINTS[game["result"]]
    if color == "black":
        score = 1 - score
    frames = game["frames"]
    if (game[color] != arm or game[other] != opponent or game["result"] != row["result"]
            or score != row["points"] or game["reason"] != row["reason"]
            or len(frames) != row["plies"] + 1 or frames[-1]["ply"] != row["plies"]
            or game["timeControl"] != {"baseSeconds": 180, "incrementSeconds": 2}):
        raise ValueError(("Invalid replay", path))
    seeds = tuple(row[k] for k in ("candidateSeed", "opponentSeed"))
    replay_seeds = tuple(json.loads(game["privateDiagnostics"][c].splitlines()[0])["seed"] for c in (color, other))
    if seeds != replay_seeds:
        raise ValueError(("Invalid replay seeds", path))
    start = 40 if color == "white" else 41
    outcome = OUTCOME[score]
    if row["plies"] <= start + 2:
        category = "early-" + outcome
    else:
        snapshots = [frames[start], frames[start + 2]]
        if [f["ply"] for f in snapshots] != [start, start + 2]:
            raise ValueError(("Misordered frames", path))
        balances = [difference(f["board"], color) for f in snapshots]
        category = "ahead" if min(balances) >= 3 else "behind" if max(balances) <= -3 else "mixed"
    return seeds, category, outcome, hashlib.sha256(raw).hexdigest()


def estimate(values):
    rng = random.Random(460012)
    samples = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(10000))
    return {"difference": statistics.mean(values), "paired95": [samples[249], samples[9749]]}


def compare(base, treatment, n):
    outcomes, milestones, by_material = Counter(), Counter(), defaultdict(Counter)
    lead_diff, win_diff = [], []
    for pair in range(n):
        leads, wins = [], []
        for color in COLORS:
            seeds, category, original, _ = base[pair, color]
            new_seeds, new_category, new_outcome, _ = treatment[pair, color]
            if seeds != new_seeds:
                raise ValueError(("Unpaired seeds", pair, color))
            transition = category + "/" + new_category
            outcomes[original + "/" + new_outcome] += 1
            milestones[transition] += 1
            by_material[transition][original + "/" + new_outcome] += 1
            leads.append(int(new_category == "ahead") - int(category == "ahead"))
            wins.append(int(new_outcome == "W") - int(original == "W"))
        lead_diff.append(statistics.mean(leads))
        win_diff.append(statistics.mean(wins))
    return dict(games=2*n, outcomes=outcomes, milestones=milestones, outcomesByMilestone=by_material,
                sustainedLead=estimate(lead_diff), outrightWins=estimate(win_diff))


def analyze(root):
    arms, panel = PANELS[root.name]
    if not (root / "decision.json").is_file() or (root / "error.json").exists():
        raise ValueError("Study must have a clean terminal decision")
    report = {}
    for opponent, pairs in panel.items():
        directory = root / "screen" / opponent / "games"
        games = {}
        digests = []
        expected = {(directory / f"{arm}-{p:03d}-{c}.row.json") for arm in arms for p in range(pairs) for c in COLORS}
        if set(directory.glob("*.row.json")) != expected:
            raise ValueError(("Incomplete or extra games", opponent))
        for arm in arms:
            block = {(p,c): load_game(directory / f"{arm}-{p:03d}-{c}.row.json", arm, opponent, p, c)
                     for p in range(pairs) for c in COLORS}
            identities = [block[p,c][0] for p in range(pairs) for c in COLORS]
            if any(block[p,"black"][0] != block[p,"white"][0] for p in range(pairs)) or len(set(identities)) != pairs:
                raise ValueError(("Seed/seat schedule", arm, opponent))
            games[arm] = block
            digests.extend([arm, p, c, *row[0], row[-1]] for (p,c),row in block.items())
        report[opponent] = {"reference": arms[0], "variants": {
            arm: compare(games[arms[0]], games[arm], pairs) for arm in arms[1:]},
            "replayManifestSHA256": hashlib.sha256(json.dumps(digests).encode()).hexdigest()}
    return {"study": root.name, "comparisons": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    print(json.dumps(analyze(parser.parse_args().study), indent=2))
