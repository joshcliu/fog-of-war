"""Independent private-wire checks for the native carry image."""
import json
import os
from pathlib import Path
from subprocess import run
import time

from benchmarks.overflow_fork.family import referee
from benchmarks.v5_deadline_reserve import player


def wire(brain, engine, side, views, seed, image=None, bank=180):
    env = os.environ.copy()
    env.pop("FOW_OPENING_TREE", None)
    env.pop("FOW_OPENING_CONTROL_MOVE", None)
    if image:
        env["FOW_OPENING_TREE"] = str(image)
    lines = []
    for idx, (actual, observations) in enumerate(views, 1):
        lines.append(player.wire(idx, actual, "-", bank, time.monotonic()+min(bank, 60), observations))
    proc = run([brain, "candidate", side, str(seed), engine, "4"], input=b"".join(lines),
               capture_output=True, timeout=60, env=env, check=True)
    ready, *lines = proc.stdout.splitlines()
    assert ready == b"READY", proc.stderr[-500:]
    return [json.loads(line) for line in lines]


def checks(out, engine, seed, frozen_brain=None):
    header, *panel = map(json.loads, (out / "panel.jsonl").read_text().splitlines())
    move = header["move"]
    board = referee.FowBoard()
    first = referee.observation(board, True)
    first_black = referee.observation(board, False)
    board.push_uci(move)
    own = referee.observation(board, True)
    black_now = referee.observation(board, False)
    classes = {}
    for action in referee.fow_moves(board):
        after = board.copy()
        after.push(action)
        classes.setdefault(referee.observation(after, True), []).append(action.uci())
    actual = {r["view"]: sorted(r["replies"]) for r in panel}
    assert actual == {k: sorted(v) for k, v in classes.items()} and len(actual) == len(panel)
    assert len(sum(classes.values(), [])) == 20
    brain, image = out/"brain", out/"white.tree"
    corrupt = out/"truncated.tree"
    with corrupt.open("xb") as f:
        f.write(image.read_bytes()[:image.stat().st_size//2])
    start = [("-", [first])]
    plain = wire(brain, engine, "w", start, seed)
    rejected = wire(brain, engine, "w", start, seed, corrupt)
    fields = ["choice", "iterations", "expansions", "positions", "rootWorlds", "carriedWorlds", "infosets", "pmax"]
    def stable(rows):
        return [[r[k] for k in fields] for r in rows]
    assert rejected[0]["openingRejected"] and stable(plain) == stable(rejected)
    parity = {}
    if frozen_brain:
        for side, opening in [("w", start), ("b", [("-", [first_black, black_now])])]:
            row = wire(brain, engine, side, opening, seed)
            frozen = wire(frozen_brain, engine, side, opening, seed)
            assert stable(row) == stable(frozen)
            parity[side] = stable(row)
    tests = []
    # The referee constructs the opponent moves. Only the two observations
    # and the player's actual first move cross the worker boundary.
    for i, reply in enumerate(sorted(a for values in classes.values() for a in values)[:4]):
        after = board.copy()
        after.push_uci(reply)
        view = referee.observation(after, True)
        records = wire(brain, engine, "w", start+[(move, [own, view])], seed+i, image, bank=15)
        if "preparedTreeNodes" not in records[0]:
            assert "deadline" in records[0]["openingRejected"].lower()
            assert records[0]["choice"] in {m.uci() for m in referee.fow_moves(referee.FowBoard())}
            tests.append(dict(reply=reply, rejected=records[0]["openingRejected"],
                              load=records[0]["openingLoadSeconds"]))
            continue
        assert records[0]["choice"] == move and records[0]["preparedTreeNodes"] == header["nodes"]
        assert "preparedTreeNodes" not in records[1] and records[1]["positions"] == len(classes[view])
        assert records[1]["choice"] in {x.uci() for x in referee.fow_moves(after)}
        assert records[1]["carriedWorlds"] == next(r["offPath"]+r["actualRoots"] for r in panel if r["view"]==view)
        tests.append(dict(reply=reply, choice=records[1]["choice"], load=records[0]["openingLoadSeconds"],
                          carried=records[1]["carriedWorlds"], positions=records[1]["positions"]))
    black = wire(brain, engine, "b", [("-", [first_black, black_now])], seed, image)
    assert "preparedTreeNodes" not in black[0] and "openingRejected" not in black[0]
    gains = [r["actualExpanded"] - r["ordinaryActualExpanded"] for r in panel]
    timely=all("rejected" not in t and t["load"]<.5 for t in tests)
    return dict(passed=timely and header["loadSeconds"]<.5 and sum(gains)>0 and any(
        g>0 and len(r["replies"])>1 for g,r in zip(gains,panel)), opening=move,
        nodes=header["nodes"], bytes=header["bytes"], loadSeconds=header["loadSeconds"],
        preparedExpanded=sum(r["actualExpanded"] for r in panel),
        ordinaryExpanded=sum(r["ordinaryActualExpanded"] for r in panel), replyClasses=len(panel),
        totalLegalReplies=sum(map(len,classes.values())), hiddenClassImproved=any(
            g>0 and len(r["replies"])>1 for g,r in zip(gains,panel)), shortClockReceipts=tests,
        flagOffParity=parity, damagedImageRecovered=True, blackAbstained=True)
