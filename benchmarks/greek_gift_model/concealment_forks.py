"""Seal a concealment-based choice from private search roots, then grade its paired continuations."""
from collections import defaultdict
from functools import lru_cache
import gzip
import json
from math import isfinite
from pathlib import Path
import random
from statistics import mean

from benchmarks.greek_gift_model.prepare_defense import OUT, ROOT, compute_slot, hash_file, read, save
from referee import FowBoard, observation

STUDY = ROOT / "results/sketch5-v6-paired-preference-2026-11-21-v1"
DESIGN = Path(__file__).with_name("concealment_forks_protocol.json")


@lru_cache(maxsize=16384)
def world_features(fen, first, second):
    board = FowBoard(fen)
    defender = not board.turn
    prior = observation(board, defender)
    hidden = []
    both_quiet = True
    for action in (first, second):
        move = board.parse_uci(action)
        quiet = not (board.is_capture(move) or move.promotion)
        board.push(move)
        hidden.append(observation(board, defender) == prior)
        if quiet and board.king(defender) is not None:
            quiet = (not board.is_attacked_by(not defender, board.king(defender))
                     and not board.is_attacked_by(defender, board.king(not defender)))
        else:
            quiet = False
        both_quiet &= bool(quiet)
        board.pop()
    return hidden[0], hidden[1], both_quiet


def propose(packet):
    actions = [packet["row"][name] for name in ("move", "pairAlternative")]
    assert actions[0] != actions[1]
    roots = packet["weightedSearchRoots"]
    mass = sum(w for _, w in roots)
    assert mass > 0 and all(isfinite(w) and w >= 0 for _, w in roots)
    values = [0., 0., 0.]
    for fen, weight in roots:
        for i, feature in enumerate(world_features(fen, *actions)):
            values[i] += weight * int(feature)
    a, b, quiet = (v / mass for v in values)
    return dict(moves=actions, hidden=[a, b], jointQuiet=quiet, useAlternative=quiet >= .9 and b-a >= .25,
                ply=packet["ply"], roots=len(roots))


def load_replay(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def grade(path, proposal, opening):
    prefix = load_replay(path / "prefix.json.gz")["frames"]
    ply = proposal["ply"]
    assert len(prefix) == ply + 1 and read(path/"enrollment.json")["opening"] == opening
    opponent = "white" if ply % 2 else "black"
    spec = read(path/"spec.json")
    assert spec["side"] == ply % 2
    points = [0., 0.]
    actual_hidden = [None, None]
    for i, seed in enumerate(spec["futureSeeds"]):
        pair = read(path / f"pair-{i}.json")
        assert pair["seed"] == seed
        for arm, name in enumerate(("a", "b")):
            game = load_replay(path / f"r{i}-{name}.json.gz")
            frames = game["frames"]
            assert frames[:ply+1] == prefix and frames[ply+1]["move"] == proposal["moves"][arm] == pair["actions"][name]
            terminal = game["outcome"]
            assert terminal == pair["arms"][name]["outcome"] and terminal["failedSide"] is None
            result = terminal["result"]
            assert result in ("1-0", "0-1", "1/2-1/2")
            points[arm] += .5 if result == "1/2-1/2" else int((result == "1-0") == (ply % 2 == 0))
            hidden = frames[ply][opponent] == frames[ply+1][opponent]
            assert i == 0 or actual_hidden[arm] == hidden
            actual_hidden[arm] = hidden
    assert len(spec["futureSeeds"]) == 4
    return dict(id=path.name, opening=opening, points=points, actualHidden=actual_hidden, **proposal)


def report(rows):
    switched = [r for r in rows if r["useAlternative"]]
    groups = defaultdict(list)
    for r in rows:
        a, b = r["points"]
        groups[r["opening"]].append((b-a)/4 if r["useAlternative"] else 0.)
    means = [mean(v) for v in groups.values()]
    rng = random.Random(2472163217)
    draws = sorted(mean(rng.choices(means, k=len(means))) for _ in range(4000))
    return dict(decisions=len(rows), families=len(groups), switches=len(switched),
                changedFamilies=len({r["opening"] for r in switched}), gain=mean(means),
                interval=[draws[99], draws[3899]], nativePoints=sum(r["points"][0] for r in rows),
                selectedPoints=sum(r["points"][int(r["useAlternative"])] for r in rows),
                changedNativePoints=sum(r["points"][0] for r in switched),
                changedAltPoints=sum(r["points"][1] for r in switched),
                actualBetterConcealed=sum(r["actualHidden"] == [False, True] for r in switched),
                actualWorseConcealed=sum(r["actualHidden"] == [True, False] for r in switched),
                brier=mean((p-y)**2 for r in rows for p,y in zip(r["hidden"],r["actualHidden"])))


def main():
    paths = sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(paths) == 186
    sealed_file = OUT / "private-concealment-forks-decisions.json"
    save(sealed_file, {p.parent.name:propose(read(p)) for p in paths})
    proposals = read(sealed_file)
    evaluation = {r["id"]: r["key"] for r in read(STUDY/"sealed-choices.json")}
    assert len(evaluation) == 78
    panels = {"evaluation": [], "earlier": []}
    for path in paths:
        folder = path.parent
        opening = read(folder / "enrollment.json")["opening"]
        if folder.name in evaluation:
            assert evaluation[folder.name] == opening
        panel = "evaluation" if folder.name in evaluation else "earlier"
        panels[panel].append(grade(folder, proposals[folder.name], opening))
    assert {r["opening"] for r in panels["evaluation"]}.isdisjoint(r["opening"] for r in panels["earlier"])
    summaries = {k:report(rows) for k,rows in panels.items()}
    primary = summaries["evaluation"]
    advance = primary["changedFamilies"] >= 6 and primary["gain"] >= .03 and primary["interval"][0] > 0
    save(OUT/"private-concealment-forks-results.json", dict(protocol=hash_file(DESIGN), source=hash_file(Path(__file__)),
         predictions=hash_file(sealed_file), panels=panels, summary=summaries, advance=advance))
    print(json.dumps(dict(advance=advance, summary=summaries)))


if __name__ == "__main__":
    with compute_slot("Grade concealed alternative moves on frozen live-game forks"):
        main()
