"""Compare replies to matched private inputs using archived terminal forks."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys


def load_game(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def compare(directory, left, right, ply, side):
    games = [load_game(directory / (tag + ".json.gz")) for tag in (left, right)]
    traces = [game["trace"] for game in games]
    moves = [[row["move"] for row in trace[ply:]] for trace in traces]
    assert [r["move"] for r in traces[0][:ply]] == [r["move"] for r in traces[1][:ply]]
    focal = ("white", "black")[side]
    rival = ("black", "white")[side]
    difference = next((i for i, pair in enumerate(zip(*moves)) if pair[0] != pair[1]), None)
    outcomes = [game["outcome"] for game in games]
    result = dict(id=directory.name, tags=[left, right], focal=focal,
                  focalMoves=[seq[0] if seq else None for seq in moves],
                  firstDifferentOffset=difference, outcomes=outcomes,
                  differentOutcome=outcomes[0]["result"] != outcomes[1]["result"],
                  replyAvailable=all(len(seq) >= 2 for seq in moves))
    if result["replyAvailable"]:
        assert all(trace[ply]["side"] == focal and trace[ply+1]["side"] == rival for trace in traces)
        # The rival's earlier seat state is cloned. Its next wire packet consists of the
        # views before and after the focal move plus the rival's own bank.
        packets = [(game["frames"][ply][rival], game["frames"][ply+1][rival],
                    game["frames"][ply+1]["clocks"][1-side]) for game in games]
        banks = [trace[ply+1].get("bank") for trace in traces]
        for packet, bank in zip(packets, banks):
            if bank is not None:
                # Referee frames round clocks to microseconds.
                assert abs(packet[2] - bank) < 0.000002
        result.update(samePrivateReplyInput=packets[0] == packets[1] and banks[0] == banks[1],
                      replies=[seq[1] for seq in moves], differentReply=moves[0][1] != moves[1][1])
    return result


def summarize(rows):
    counts = Counter()
    for row in rows:
        counts["pairs"] += 1
        counts["differentOutcome"] += row["differentOutcome"]
        counts["forfeitedBranches"] += sum(bool(o.get("failedSide")) for o in row["outcomes"])
        if row["replyAvailable"]:
            counts["bothReplied"] += 1
            if row["samePrivateReplyInput"]:
                counts["sameReplyInput"] += 1
                counts["sameInputDifferentReply"] += row["differentReply"]
                counts["sameInputDifferentReplyAndOutcome"] += row["differentReply"] and row["differentOutcome"]
    return dict(counts)


def forced(panel):
    groups = defaultdict(list)
    for folder in ("control", "pilot"):
        for file in sorted((panel / folder).glob("*/result.json")):
            record = json.loads(file.read_text())
            if not record["enrolled"]:
                continue
            d = file.parent
            ply = len(load_game(d / "prefix.json.gz")["trace"])
            for i, _ in enumerate(record["pairs"]):
                receipt = json.loads((d / f"pair-{i}.json").read_text())
                a, b = (receipt["arms"][tag] for tag in ("a", "b"))
                assert a["probes"] == b["probes"] and a["startClocks"] == b["startClocks"]
                assert all(x["workers"] == y["workers"] for x, y in zip(a["snapshot"], b["snapshot"], strict=True))
                row = compare(d, f"r{i}-a", f"r{i}-b", ply, record["spec"]["side"])
                assert row["focalMoves"] == [receipt["actions"]["a"], receipt["actions"]["b"]]
                groups[folder].append(row)
    return groups


def allocator(panel):
    groups = defaultdict(list)
    for file in sorted(panel.glob("terminal-*/result.json")):
        record = json.loads(file.read_text())
        if record["status"] != "complete":
            continue
        d = file.parent
        spec = json.loads((d / "spec.json").read_text())
        seeds = {tag: seed for _, tag, seed in spec["arms"]}
        for tag in ("nativeRepeat", "leader", "challenger"):
            assert seeds[tag] == seeds["native"]
            groups[tag].append(compare(d, "native", tag, spec["ply"], spec["side"]))
    return groups


if __name__ == "__main__":
    source = Path(sys.argv[2])
    groups = {"forced": forced, "allocator": allocator}[sys.argv[1]](source)
    print(json.dumps(dict(source=str(source), counts={k: summarize(v) for k, v in groups.items()},
                          rows=groups), indent=2))
