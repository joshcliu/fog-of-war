"""Audit actual reply coverage on the first return turn of each completed fork."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path


def audit(folder):
    result = json.loads((folder / "result.json").read_bytes())
    per_arm = {arm: Counter() for arm in ("wide", "deep")}
    same_line = Counter()
    pairs = 0
    for path in (folder / "forks").glob("*/receipt.json"):
        case = json.loads(path.read_bytes())
        if not case["enrolled"]:
            continue
        pairs += 1
        ply = case["targetPly"]
        side = ("white", "black")[case["side"]]
        replies = {}
        for arm, counts in per_arm.items():
            with gzip.open(path.parent / (arm + ".json.gz"), "rt") as stream:
                replay = json.load(stream)
            trace = replay["trace"]
            assert replay["outcome"] == case["outcomes"][arm]
            assert trace[ply]["move"] == case["probes"][arm]["selected"]
            if ply + 2 >= len(trace):
                counts["noRecordedReturn"] += 1
                continue
            reply = trace[ply + 1]["move"]
            turn = trace[ply + 2]
            assert turn["ply"] == ply + 2 and turn["side"] == side
            counts["recordedReturns"] += 1
            if turn.get("decisionSource") == "search":
                seen = set(turn["priorReplyMoves"].split())
                deep = set(turn["priorDeepReplyMoves"].split())
                assert deep <= seen
            else:
                seen, deep = set(), set()
                counts["returnWithoutSearch"] += 1
            counts["actualReplyPreviouslySearched"] += reply in seen
            counts["actualReplyWithFollowup"] += reply in deep
            replies[arm] = (reply, reply in deep)
        if len(replies) == 2 and not case["changed"] and replies["wide"][0] == replies["deep"][0]:
            same_line["pairs"] += 1
            for arm, (_, hit) in replies.items():
                same_line[arm] += hit
    assert pairs == result["enrolled"]
    return {"enrolled": pairs, "perArm": per_arm, "sameOwnMoveAndOpponentReply": same_line}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    print(json.dumps(audit(parser.parse_args().study), indent=2))
