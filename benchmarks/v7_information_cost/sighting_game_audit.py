"""Audit matched clocks, moves and private capture opportunities in the complete field."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from statistics import median

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v7_compiled_view.terminal_audit import loser_case
from benchmarks.public_policy.private_stream import chess, export_actor
from benchmarks.v7_information_cost.sighting_followup import FIELD, load, private_targets
from benchmarks.v7_information_cost import queen_location as data


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(row):
    game_id = row["id"]
    path = FIELD / "match" / game_id
    replay = load(path / "replay.json.gz")
    frames = replay["frames"]
    side = row["color"]
    rival = "white" if side == "black" else "black"
    receipt = load(path / "receipt.json")
    score = load(path / "score.json")
    assert replay["id"] == score["id"] == game_id
    assert receipt["clock"] == [180, 2] and replay["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
    focal = receipt["commands"][int(side == "black")]
    assert "FOGITOS_SIGHTING=" + str(int(row["arm"] == "weighted")) in focal
    assert focal[focal.index("--brain") + 1].endswith("/" + FIELD.name + "/brain")
    if row["forfeit"]:
        assert replay.get("failedSide") == score["forfeit"] == row["forfeit"]
    audit_frames(replay, 800)
    white_points = {"1-0": 1., "1/2-1/2": .5, "0-1": 0.}[replay["result"]]
    assert row["points"] == score["points"] == (white_points if side == "white" else 1 - white_points)
    terminal_loss = None
    if row["points"] == 0 and replay["reason"] == "King capturable":
        with gzip.open(path/(side+".jsonl.gz"), "rt") as trace:
            decisions = [json.loads(line) for line in trace][:row["accepted"]]
        terminal_loss = loser_case(path, replay, decisions, row)
    opportunities = []
    decisions = export_actor(replay, rival)
    for decision in decisions:
        f = decision["features"]
        ply = f["ply"]
        if not ply:
            continue
        targets = private_targets(frames[ply - 1][rival], f["view"],
                                  [chess.Move.from_uci(u) for u in f["legal"]], rival == "white")
        if targets:
            opportunities.append(dict(ply=ply, moveBefore=frames[ply]["move"],
                                      targets=sorted(targets), reply=decision["target"],
                                      accepted=decision["target"] in targets, menu=len(f["legal"])))
    commands = [[s.replace(game_id, "GAME").replace("FOGITOS_SIGHTING=1", "FOGITOS_SIGHTING=X")
                  .replace("FOGITOS_SIGHTING=0", "FOGITOS_SIGHTING=X") for s in cmd]
                for cmd in receipt["commands"]]
    return dict(id=game_id, seed=row["seed"], color=side, opponent=row["opponent"], arm=row["arm"],
                points=row["points"], reason=row["reason"], terminalLoss=terminal_loss, forfeit=row["forfeit"], turns=row["accepted"],
                beliefSeconds=row["beliefSeconds"], endBank=row["endBank"], sources=row["sources"],
                applied=row["applied"], answers=row["sightingAnswers"], responderDecisions=len(decisions),
                boardPlies=len(frames)-1, opportunities=opportunities, replaySHA256=file_digest(path/"replay.json.gz"),
                invocationSHA256=hashlib.sha256(json.dumps(commands).encode()).hexdigest())


def summarize(games):
    chances = [g["opportunities"] for g in games if g["opportunities"]]
    loss = [g["terminalLoss"] for g in games if g["terminalLoss"]]
    return dict(kingLosses=len(loss), currentlyVisibleAttacker=sum(bool(l["visibleAttackers"]) for l in loss),
                provableFromCurrentView=sum(bool(l["certifiedAttackers"]) for l in loss),
                kingLossWithSafeAlternative=sum(bool(l["survivingMovesOnRefereeBoard"]) for l in loss),
                games=len(games), points=sum(g["points"] for g in games),
                wins=sum(g["points"] == 1 for g in games), draws=sum(g["points"] == .5 for g in games),
                losses=sum(g["points"] == 0 for g in games), forfeits=sum(bool(g["forfeit"]) for g in games),
                gamesWithOffer=len(chances), acceptedFirst=sum(c[0]["accepted"] for c in chances),
                offers=sum(map(len, chances)), acceptedAll=sum(c["accepted"] for game in chances for c in game),
                responderDecisions=sum(g["responderDecisions"] for g in games), focalTurns=sum(g["turns"] for g in games),
                activeTurns=sum(g["applied"] for g in games), repliesAnswered=sum(g["answers"] for g in games),
                medianGamePlies=median(g["boardPlies"] for g in games),
                totalBeliefSeconds=sum(g["beliefSeconds"] for g in games),
                medianEndBank=median(g["endBank"] for g in games))


def run():
    rows = load(FIELD/"match-roster.json")
    closed = [json.loads(s) for s in (FIELD/"match-closed.jsonl").read_text().splitlines()]
    assert len(rows) == len(closed) == 144 and all(r["ok"] for r in closed)
    records = {r["row"]["id"]: r["row"] for r in closed}
    assert len(records) == 144 and file_digest(FIELD/"brain") == load(FIELD/"build.json")["brain"]
    games = []
    pairs = defaultdict(list)
    for row in rows:
        r = records[row["id"]]
        assert r == load(FIELD/"match"/r["id"]/"audited.json")
        g = audit(r)
        pairs[g["seed"], g["opponent"], g["color"]].append(g)
        games.append(g)
    for pair in pairs.values():
        assert {g["arm"] for g in pair} == {"off", "weighted"}
        assert pair[0]["invocationSHA256"] == pair[1]["invocationSHA256"]
    assert len(pairs) == 72
    common = load(FIELD/"match-sighting-audit.json")
    divergence = {(r["seed"],r["rival"],r["side"]):r for r in common["cases"]}
    assert divergence.keys()==pairs.keys()
    splits = Counter()
    comparisons = []
    for key,pair in sorted(pairs.items()):
        off, on = sorted(pair, key=lambda i:i["arm"])
        change = on["points"]-off["points"]
        splits["improved" if change>0 else "worsened" if change<0 else "tied"] += 1
        diff = divergence[key]
        comparisons.append(dict(seed=key[0], opponent=key[1], color=key[2], gain=change,
                                ids=[off["id"],on["id"]],points=[off["points"],on["points"]],
                                plies=[off["boardPlies"],on["boardPlies"]], divergence=diff))
    examples = {}
    for label, sign in (("improved",1),("worsened",-1)):
        eligible = [r for r in comparisons if r["gain"]*sign>0 and "branches" in r["divergence"]]
        # Reproducible illustration: first choose common prefixes on which at least
        # one branch immediately offered the rival a cheap capture, then earliest ply.
        eligible.sort(key=lambda r:(not any(b["newCheapOffer"] for b in r["divergence"]["branches"].values()),
                                    r["divergence"]["ply"],r["ids"]))
        if eligible: examples[label] = eligible[0]
    panels = {op:{arm:summarize([g for g in games if g["opponent"] == op and g["arm"] == arm])
                  for arm in ("off", "weighted")} for op in sorted({g["opponent"] for g in games})}
    out = FIELD/"match-private-offers.json"
    data.save(out, dict(panels=panels, pairedChanges=splits, examples=examples, comparisons=comparisons, games=games))
    print("audited", len(games), "games", dict(splits), flush=True)


if __name__ == "__main__":
    with data.compute_slot("Audit normal-clock field outcomes and private opponent replies"):
        run()
