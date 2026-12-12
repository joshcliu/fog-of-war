"""Recount the matched tournament and grade actual king coverage from each seat's private roots."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as admission
from benchmarks.king_support.games import activation, summarize
from benchmarks.king_support.playing_build import ARCHIVE
from benchmarks.leaf_learning.closed_review import final_decision, material
from benchmarks.live_belief.study import audited_result
from benchmarks.private_danger.histogram import king_square
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha


def grade_seat(spec, replay, rows, summary):
    """True positions are introduced only after the game to score the recorded choices."""
    white = spec["color"] == "white"
    side = spec["color"]
    enemy = "k" if white else "K"
    frames = replay["frames"]
    board = FowBoard()
    log = {r["ply"]: r for r in rows}
    counts = Counter()
    usage = []
    last = None
    for index, frame in enumerate(frames[:-1]):
        uci = frames[index + 1]["move"]
        if board.turn == white:
            row = log.pop(index)
            view = observation(board, white)
            assert frame[side] == view and row["move"] == uci
            kings = [king_square(fen, enemy) for fen in row["roots"]]
            actual = board.king(not white)
            info = row.get("kingSupport") or {}
            used = bool(info.get("used"))
            if used:
                assert len(kings) == 32 and len(set(kings)) == info["represented"]
                usage.append((info["seconds"], info["represented"] - info["originalLocations"]))
            if kings and enemy not in view:
                counts["hiddenSearched"] += 1
                counts["trueKingRepresented"] += actual in kings
                if used:
                    counts["hiddenWithBroadDraw"] += 1
                    counts["trueKingInBroadDraw"] += actual in kings
            if row is rows[-1]:
                guard = row.get("kingGuard") or {}
                risk = None
                if (guard.get("completed") and guard.get("digest") == row["digest"]
                        and guard.get("endpoint") == row["endpoint"]):
                    risk = guard.get("counts", {}).get(uci)
                last = dict(ply=index, move=uci, source=row["source"], worlds=row["currentWorlds"],
                            roots=len(kings), locationIncluded=actual in kings, enemyKing=chess.square_name(actual),
                            materialLead=material(board, white), privateView=view, guard=risk,
                            draw=info, ownKing=chess.square_name(board.king(white)),
                            nextRecordedMove=frames[index+2]["move"] if index+2<len(frames) else None)
        board.push_uci(uci)
    assert not log and last is not None
    if summary["score"] == 0 and summary["reason"] == "King capturable":
        last["exposure"] = final_decision(spec, frames, rows[-1])
        # A sampled position can warn about a different attack. Count the observed attacker separately.
        attack = last["exposure"]
        action = chess.Move.from_uci(last["move"])
        actual_attackers = {(chess.parse_square(a["square"]),a["piece"]) for a in attack["attackers"]}
        reproduced = with_enemy_king = actual_king = compatible = 0
        for fen in rows[-1]["roots"]:
            world = FowBoard(fen)
            if action not in fow_moves(world) or observation(world,white) != last["privateView"]:
                continue
            compatible += 1
            king_matches = world.king(not white) == chess.parse_square(last["enemyKing"])
            actual_king += king_matches
            world.push(action)
            target = world.king(white)
            enemy_survives = world.king(not white) is not None
            threat = enemy_survives and target is not None and any(
                (sq,world.piece_at(sq).symbol()) in actual_attackers for sq in world.attackers(not white,target))
            reproduced += threat
            with_enemy_king += threat and king_matches
        last["attackerCoverage"] = dict(compatible=compatible, sameAttacker=reproduced,
                                       enemyKing=actual_king, both=with_enemy_king)

    return counts, usage, last


def matched_prefixes(out, plan):
    specs = {(g["arm"], g["opponent"], g["seed"], g["color"]):g for g in plan["games"] if g["stage"]=="population"}
    receipts = []
    for (arm, op, seed, side), spec in specs.items():
        if arm != "support":
            continue
        control = specs["rerank" if op=="frozen" else "release", op, seed, side]
        views = []
        for game in (spec, control):
            folder = out/game["arm"]/game["id"]/"game"
            views.append((read(folder/"replay.json")["frames"],
                          {r["ply"]:r for r in metrics(folder/"candidate.jsonl")}))
        (frames, logs), (other, baseline) = views
        white = side=="white"
        symbol = "k" if white else "K"
        board = FowBoard()
        counted = Counter()
        first_change = None
        for i in range(min(len(frames),len(other))-1):
            assert frames[i][side] == other[i][side] and frames[i]["board"] == other[i]["board"]
            a = frames[i+1]["move"]
            b = other[i+1]["move"]
            mine = board.turn == white
            if mine and (logs[i].get("kingSupport") or {}).get("used"):
                assert symbol not in frames[i][side]
                r, c = logs[i], baseline[i]
                counted["activatedOnSharedHistory"] += 1
                if r["digest"] == c["digest"] and len(c["roots"]) == len(r["roots"]) == 32:
                    counted["sameBeliefAndWidth"] += 1
                    actual = board.king(not white)
                    found = [actual in {king_square(f,symbol) for f in x["roots"]} for x in (r,c)]
                    counted["foundSupport"] += found[0]
                    counted["foundControl"] += found[1]
                    counted["onlySupport"] += found[0] and not found[1]
                    counted["onlyControl"] += found[1] and not found[0]
            if a != b:
                first_change = dict(ply=i, by="candidate" if mine else "opponent", move=a, comparison=b,
                                    used=bool(mine and (logs[i].get("kingSupport") or {}).get("used")))
                break
            board.push_uci(a)
        receipts.append(dict(id=spec["id"], comparison=control["id"],counts=counted,firstChange=first_change))
    assert len(receipts)==72
    return receipts


def audit(path):
    plan = read(path)
    out = ROOT / plan["output"]
    assert read(out / "protocol.json") == plan
    official = read(out / "review.json")
    receipt = read(out / "qualification.json")
    assert receipt["wire"]["parent"] == receipt["wire"]["off"] == receipt["wire"]["on"]
    assert sha(ROOT/"dist/fogitos-king-support-rc1-package2.zip") == sha(out/ARCHIVE) == plan["expectedArchive"] == receipt["archive"] == official["archive"]
    assert sha(ROOT/plan["archives"]["release"]) == "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
    assert sha(ROOT/plan["archives"]["rerank"]) == "b672c9df6c5ec319dc3a3f408de5b11b777879b032dedc321451bdaa1945f21d"
    pins = read(out/"pins.json")
    for name, digest in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[name] == digest
        if (ROOT/name).is_file():
            assert sha(ROOT/name) == digest, name
    roster = read(out/"roster.json")["bots"]
    cells = defaultdict(Counter)
    pairs = defaultdict(dict)
    location_scores = defaultdict(dict)
    rows = []
    usage = []
    decisions = []
    frozen_opponent_decisions = []
    for spec in plan["games"]:
        arm, op, stage, side = (spec[k] for k in ("arm","opponent","stage","color"))
        other = "black" if side == "white" else "white"
        folder = out/arm/spec["id"]/"game"
        game = read(folder/"summary.json")
        assert spec == read(folder/"spec.json") and all(game[k] == v for k,v in spec.items())
        replay = read(folder/"replay.json")
        assert game["failure"] is None and game["reason"] == replay["reason"]
        assert replay[side] == read(folder/"candidate.launch.json")["candidate"] == plan["labels"][arm]
        assert replay[other] == roster[op]["label"]
        logs = [metrics(folder/(role+".jsonl")) for role in ("candidate","opponent")]
        report = audited_result(replay, logs, game, [roster["candidate"],roster[op]], plan["clocks"][stage])
        recorded = read(folder/"audit.json")
        assert recorded["passed"] and all(recorded[k] == v for k,v in report.items())
        tally = activation(logs[0], arm)
        assert tally == read(folder/"activation.json")
        if op == "frozen":
            assert read(folder/"opponent.launch.json")["candidate"] == replay[other] == plan["labels"]["release"]
            activation(logs[1], "release")
        score = ({"1-0":1.0, "0-1":0.0, "1/2-1/2":0.5}[replay["result"]])
        assert (score if side=="white" else 1-score) == game["score"]
        cell = cells["/".join((stage,arm,op))]
        cell.update(tally)
        cell.update(games=1, points=game["score"])
        cell[{1:"wins",0:"losses",.5:"draws"}[game["score"]]] += 1
        if stage == "population":
            key = (spec["seed"], side)
            assert key not in pairs[arm,op]
            pairs[arm,op][key] = game["score"]
            coverage, durations, end = grade_seat(spec, replay, logs[0], game)
            cell.update(coverage)
            if coverage["hiddenSearched"]:
                location_scores[arm,op][key] = coverage["trueKingRepresented"]/coverage["hiddenSearched"]
            usage.extend(durations)
            decisions.append(dict(id=spec["id"],path=str(folder.relative_to(ROOT)),arm=arm,opponent=op,
                                  outcome=game["score"],reason=game["reason"],coverage=coverage,last=end))
            if op=="frozen":
                opponent_spec = dict(spec,color=other)
                _, _, last = grade_seat(opponent_spec, replay, logs[1], dict(game,score=1-game["score"]))
                frozen_opponent_decisions.append(dict(id=spec["id"], path=str(folder.relative_to(ROOT)),
                                                     versus=arm,color=other,outcome=1-game["score"],last=last))
        rows.append(game)
    starts = admission(sorted(out.glob("*/*/game/startup-admission.jsonl")), plan["resources"]["startupSlots"])
    assert starts["initializations"] == 2*len(rows) == 304
    verified = summarize(plan, rows)
    assert all(official[k] == v for k,v in verified.items()) and official["games"] == len(rows) and official["failures"] == 0
    intervals = {}
    for op in ("frozen","auxiliary","misty-opening"):
        direct = pairs["support",op]
        control = pairs["rerank" if op=="frozen" else "release",op]
        assert direct.keys() == control.keys()
        seeds = {s for s,_ in direct}
        strength = {s:(direct[s,"white"] + direct[s,"black"])/2 for s in seeds}
        difference = {s:strength[s]-(control[s,"white"]+control[s,"black"])/2 for s in seeds}
        intervals[op] = dict(score=interval(strength), matchedDifference=interval(difference))
        first = location_scores["support",op]
        other = location_scores["rerank" if op=="frozen" else "release",op]
        matched = {s:sum(first[s,c]-other[s,c] for c in ("white","black"))/2 for s in seeds
                   if all((s,c) in first and (s,c) in other for c in ("white","black"))}
        if matched:
            intervals[op]["kingInclusionGameMeanDifference"] = interval(matched)

    times = sorted(s*1000 for s,_ in usage)
    result = dict(archive=receipt["archive"],verified=verified,games=len(rows),starts=starts["initializations"],
                  failures=0,cells=cells,intervals=intervals,decisions=decisions,matchedPrefixes=matched_prefixes(out, plan),
                  frozenOpponentDecisions=frozen_opponent_decisions,
                  selection=dict(turns=len(times),medianMs=median(times),p95Ms=times[int(.95*(len(times)-1))],
                                 medianAdditionalLocations=median(delta for _,delta in usage)) if times else None)
    dest = out/"independent-review.json"
    if dest.exists():
        assert read(dest) == result
    else:
        save(dest, result)
    print(verified, result["selection"], flush=True)


if __name__=="__main__":
    with compute_slot("independent audit of all King Support paired games"):
        audit(Path(sys.argv[1]))
