"""Locate the first move the policy would change on actual games by the released bot."""
from collections import Counter
import gzip
import json

from benchmarks.greek_gift_model.black_repertoire import BlackRepertoire
from benchmarks.greek_gift_model.qualify_black_repertoire import DEST, black_turns
from benchmarks.greek_gift_model.prepare_defense import compute_slot, read, save
from benchmarks.v7_opening_clocks.phase_profile import MATCH


def main():
    table = read(DEST/"table.json")
    records = []
    reasons = Counter()
    for spec in read(MATCH/"match-roster.json"):
        if spec["color"] != "black":
            continue
        dest = MATCH/"match"/spec["id"]
        assert "FOW_TACTICAL32=tactical" in read(dest/"receipt.json")["commands"][1]
        with gzip.open(dest/"replay.json.gz", "rt") as file:
            game = json.load(file)
        with gzip.open(dest/"black.jsonl.gz", "rt") as file:
            recorded = [json.loads(line) for line in file]
        assert not game.get("failedSide")
        policy = BlackRepertoire(table)
        first = None
        for i,(key, views, legal, action) in enumerate(black_turns(game),1):
            if i > len(recorded):
                assert i == (len(game["frames"])-1)//2
                reasons["missing-last-receipt"] += 1
                break
            receipt = recorded[i-1]
            assert receipt["move"] == action and receipt["decision"] == i
            choice, fields = policy.propose(views, action, receipt["decisionSource"])
            assert fields["openingKey"] == key and choice in legal
            reasons[fields["bookReason"]] += 1
            if choice != action:
                first = dict(turn=i, move=action, proposed=choice, key=key)
                break
            policy.record(action)
        records.append(dict(game=spec["id"], firstChange=first))
    assert len(records)==100
    hits = [r["firstChange"] for r in records if r["firstChange"]]
    result = dict(games=len(records), interventionGames=len(hits), byTurn=dict(Counter(h["turn"] for h in hits)),
                  traceReasons=dict(reasons), distinctKeys=len({h["key"] for h in hits}), seats=records)
    save(DEST/"natural-exposure.json", result)
    print({k:v for k,v in result.items() if k!="seats"})


if __name__ == "__main__":
    with compute_slot("Check first actionable private opening disagreement in 100 natural v7 games"):
        main()
