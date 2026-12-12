"""Out-of-fixture test on private decisions from games between two frozen v7 players."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

from benchmarks.v7_target_structure import exchange_nomination as search
from benchmarks.v7_target_structure import verified_target_archive as archive
from reference.belief import BeliefLimit

exchange, forcing, ref = search.exchange, search.forcing, search.ref
ROOT = forcing.ROOT
ID = "local-v7-exchange-private-panel-2026-11-27-v1"
PLAN, OUT = ROOT/"benchmarks/plans"/(ID+".json"), ROOT/"results"/ID
SIDES = ("white", "black")


def order(value):
    return hashlib.sha256((ID+"|"+value).encode()).digest()


def register():
    groups, pins = archive.sources()
    used = forcing.read(forcing.PLAN)["panels"]
    excluded_seeds = {forcing.read(ROOT / path)["seed"] for paths in used.values() for path in paths}
    games = []
    for family in sorted(groups, key=lambda f: order(" ".join(f))):
        paths = [path for path in groups[family] if forcing.read(ROOT/path)["seed"] not in excluded_seeds]
        if not family or not paths:
            continue
        chosen = ROOT/min(paths, key=order)
        games.append(str(chosen.relative_to(ROOT)))
        for f in [chosen, *(chosen.with_name(n) for n in ("receipt.json","replay.json.gz","white.jsonl.gz","black.jsonl.gz"))]:
            pins[str(f.relative_to(ROOT))] = forcing.digest(f)
    files = [Path(__file__), Path(search.__file__), Path(exchange.__file__), Path(archive.__file__),
             Path(forcing.material.__file__), Path(ref.__file__), forcing.PLAN, search.PLAN,
             search.parity.fixture.history.LIBRARY, ROOT/"dist/fogitos-v7-tactical32.zip"]
    forcing.write(PLAN, dict(id=ID, pins=pins | {str(f.relative_to(ROOT)):forcing.digest(f) for f in files},
        games=games, selection="One archived 180+2 game per distinct prescribed two-ply opening, chosen by salted SHA256, excluding game seeds of the 68-game true-board census. In each seat count every free normal-search decision after move 2 at which the opponent just removed one of our pieces. Count those with 1 to 16 current boards, exact logged belief, and <=20,000 maximum logged boards in the private prefix. From each opening/seat take its first such turn. Select the first eight per color by fixed salted hash of the path and side. Select and seal all cases before accessing true-board or result labels for scoring. Report loss of coverage at each restriction.",
        decision="Run unmodified all-legal private nomination on the current information set. A qualifying transfer to further computation needs non-native choices in at least three opening families, at least one changed choice per seat, and >=2 available points in unique previously nonwinning seats. On action changes grade whether the actual board gains short-horizon material floor relative to the baseline; the shared policy can choose only from the actor's private sights. These are opportunity/engineering gates, independent of the original four-family/four-point material census required before gameplay. No outcome inference or substitution of the old opponent reply onto a changed view.",
        resources="One serial local archival readout, maximum 16 decision replays. Each selected prefix is independently enumerated with capacity 20,000. Count capacity refusals, stop for audit on input or endpoint mismatch. No searches in a timed game, no new seeds or strength games."))


def game(path):
    with gzip.open(path.with_name("replay.json.gz"), "rt") as file:
        return json.load(file)


def identify(path, side, frames, spec, counts):
    actor = SIDES[side]
    with gzip.open(path.with_name(actor+".jsonl.gz"), "rt") as file:
        logs = [json.loads(line) for line in file]
    own_piece = str.islower if side else str.isupper
    maximum = 0
    first = None
    for index, log in enumerate(logs):
        ply = 2*index + side
        assert index+1 == log["decision"] and log["move"] == frames[ply+1]["move"]
        maximum = max(maximum, log.get("positions", 0))
        if index < 2 or ply < len(spec["opening"]) or log["decisionSource"] != "search":
            continue
        counts["ordinaryDecisions"] += 1
        before, now = frames[ply-1][actor], frames[ply][actor]
        if sum(map(own_piece, before))-sum(map(own_piece, now)) != 1:
            continue
        counts["ownPieceJustCaptured"] += 1
        if not 1 <= log["positions"] <= 16 or log["approximateBelief"]:
            continue
        counts["smallExactEndpoint"] += 1
        if maximum > 20000:
            continue
        counts["affordablePrefix"] += 1
        if first is None:
            first = dict(path=str(path.relative_to(ROOT)), side=side, ply=ply, ordinary=log["move"],
                         worlds=log["positions"], family=spec["opening"][:2])
    return first


def select_cases(plan):
    cases = []
    counts = [Counter(), Counter()]
    for path in (ROOT/name for name in plan["games"]):
        spec = archive.verify(path)
        record = game(path)
        assert record["timeControl"] == {"baseSeconds":180, "incrementSeconds":2}
        for side in (0, 1):
            row = identify(path, side, record["frames"], spec, counts[side])
            if row:
                cases.append(row)
    selected = []
    for side in (0, 1):
        eligible = [r for r in cases if r["side"] == side]
        counts[side]["eligibleGames"] = len(eligible)
        selected.extend(sorted(eligible, key=lambda r: order(r["path"]+SIDES[side]))[:8])
    return dict(games=len(plan["games"]), counts=counts, cases=selected)


def run():
    plan = forcing.read(PLAN)
    assert all(forcing.digest(ROOT/k) == h for k,h in plan["pins"].items())
    OUT.mkdir()
    roster = select_cases(plan)
    forcing.write(OUT/"selection.json", roster)
    sealed = []
    for i, case in enumerate(roster["cases"]):
        frames = game(ROOT/case["path"])["frames"]
        side = SIDES[case["side"]]
        private = search.parity.fixture.history.private_turns(frames, side, case["ply"]//2+1)
        try:
            _, boards, _ = search.parity.fixture.history.support(side, [(m,v) for _,m,v,_ in private])
        except BeliefLimit:
            sealed.append(dict(case=i, capacity=True))
            continue
        if len(boards) != case["worlds"] or any(b.halfmove_clock for b in boards):
            forcing.write(OUT/"failure.json",dict(case=i,expected=case["worlds"],actual=len(boards),
                                                  halfmoves=sorted({b.halfmove_clock for b in boards})))
            raise ValueError("private support mismatch")
        start = time.monotonic()
        decision = search.select(boards, case["ordinary"])
        decision["seconds"] = time.monotonic()-start
        f = OUT/f"private-{i:02}.json"
        forcing.write(f,decision)
        sealed.append(dict(case=i, file=f.name, sha256=forcing.digest(f), changed=decision["selected"]!=case["ordinary"]))
    forcing.write(OUT/"sealed.json",sealed)
    changes = []
    for decision in sealed:
        if not decision.get("changed"):
            continue
        case = roster["cases"][decision["case"]]
        record = game(ROOT/case["path"])
        board = ref.FowBoard()
        for frame in record["frames"][1:case["ply"]+1]:
            board.push_uci(frame["move"])
        row = forcing.read(OUT/decision["file"])
        root = search.parity.canonical(board)
        assert root in row["ordinaryFloors"]
        # Evaluate this policy exactly as selected on the whole private support.
        policy = {tuple(v["sights"]):v["action"] for v in row["plans"]}
        actor = board.turn
        setup = board.parse_uci(row["selected"])
        paid = exchange.gain(board, setup)
        count = Counter([ref.position_key(board)])
        forcing.material.push(board, setup, count)
        first = exchange.end_value(ref.outcome(board,count), actor)
        scores = []
        setup_sight = ref.observation(board,actor)
        if first is not None:
            scores.append(first)
        else:
            for m in ref.fow_moves(board):
                net = paid-exchange.gain(board,m)
                key = forcing.material.push(board,m,count)
                try:
                    value = exchange.end_value(ref.outcome(board,count),actor)
                    if value is None:
                        move = policy[setup_sight,ref.observation(board,actor)]
                        value = exchange.continuations(board,count,net,actor)[move]
                    scores.append(value)
                finally:
                    forcing.material.pop(board,key,count)
        ordinary = row["ordinaryFloors"][root]
        assert min(scores) >= ordinary
        point = 0.5 if record["result"] == "1/2-1/2" else float(record["result"] == ("1-0" if actor else "0-1"))
        changes.append(dict(case=decision["case"], side=case["side"], family=case["family"], move=row["selected"],
                            ordinary=case["ordinary"], nativeFloor=ordinary, chosenFloor=min(scores), originalPoints=point))
    spare = sum(1-r["originalPoints"] for r in changes)
    groups = len({tuple(r["family"]) for r in changes})
    forcing.write(OUT/"result.json",dict(protocol=forcing.digest(PLAN), sealed=forcing.digest(OUT/"sealed.json"),
        verified=len(sealed)-sum(bool(r.get("capacity")) for r in sealed), changes=changes,
        groups=groups, sparePoints=spare, passes=groups>=3 and {r["side"] for r in changes}=={0,1} and spare>=2))
    print("games, cases, changes, spare points", roster["games"], len(sealed), len(changes), spare)


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("use register or no arguments")
