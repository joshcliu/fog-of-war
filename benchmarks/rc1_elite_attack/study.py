"""Measure unseen king pressure on matched public positions with blinded RC1 predictions."""
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_defense_hazard.elite_replay import predict, read


def keyed(plan, *parts):
    return sha256("/".join(map(str, (plan["id"], *parts))).encode()).hexdigest()


def opening(game):
    return " ".join(f["move"] for f in game["frames"][1:9])


def prefix(game, ply):
    board = referee.FowBoard()
    repetitions = Counter([referee.position_key(board)])
    for frame in game["frames"][1:ply+1]:
        board.push_uci(frame["move"])
        assert referee.observation(board, board.turn) == frame["white" if board.turn else "black"]
        repetitions[referee.position_key(board)] += 1
    assert not referee.outcome(board, repetitions)
    return board, repetitions


def classify(board, repetitions, thorough=False):
    actor = board.turn
    options = {}
    for action in referee.fow_moves(board):
        board.push(action)
        key = referee.position_key(board)
        repetitions[key] += 1
        terminal = referee.outcome(board, repetitions)
        kind = "quiet"
        if terminal:
            result = terminal[0]
            kind = "draw" if result == "1/2-1/2" else ("win" if (result == "1-0") == actor else "loss")
        else:
            attackers = board.attackers(actor, board.king(board.turn))
            if attackers:
                view = referee.observation(board, board.turn)
                kind = "visible" if any(view[s] != "?" for s in attackers) else "hidden"
        row = {"kind": kind}
        if thorough and kind in ("hidden", "visible"):
            defenses = referee.fow_moves(board)
            escape = []
            for defense in defenses:
                board.push(defense)
                if not board.is_attacked_by(actor, board.king(not actor)):
                    escape.append(defense.uci())
                board.pop()
            row.update(attackers=[referee.chess.square_name(s) for s in attackers],
                       escapeCount=len(escape), replyCount=len(defenses))
        options[action.uci()] = row
        repetitions[key] -= 1
        board.pop()
    return options


def select(plan):
    teams = [r["name"] for r in read(ROOT/plan["ranking"])["ranks"] if r["rank"] <= 5]
    old = [g for g in read(ROOT/plan["excludedPublicRoster"]) if g["split"] != "linux"]
    excluded_ids = {g["id"] for g in old}
    opens = {g["opening"] for g in old}
    manifest = read(ROOT/plan["manifest"])
    assert manifest["bothTop20"]
    games = defaultdict(list)
    for entry in manifest["games"]:
        if entry["id"] in excluded_ids:
            continue
        g = read(ROOT/entry["path"])
        if (g["timeControl"] != {"baseSeconds":180, "incrementSeconds":2}
                or len(g["frames"]) <= plan["plies"][0]+1 or opening(g) in opens):
            continue
        for side in ("white", "black"):
            if g[side] in teams:
                games[g[side]].append((keyed(plan,g[side],g["id"]),side,entry))
    pending = {team:deque(sorted(games[team])[:plan["maxExaminedGamesPerTeam"]]) for team in teams}
    counts, scanned = Counter(), Counter()
    used_ids, selected = set(), []
    while any(pending[t] and counts[t]<plan["casesPerTeam"] for t in teams):
        for team in teams:
            if not pending[team] or counts[team] >= plan["casesPerTeam"]:
                continue
            _, side, entry = pending[team].popleft()
            game = read(ROOT/entry["path"])
            family = opening(game)
            if family in opens or game["id"] in used_ids:
                continue
            lo, hi = plan["plies"]
            plies = [p for p in range(lo, min(hi+1, len(game["frames"])-1)) if p%2 == int(side=="black")]
            for ply in sorted(plies,key=lambda p:keyed(plan,game["id"],p))[:plan["sampledTurnsPerGame"]]:
                scanned[team] += 1
                board, visits = prefix(game, ply)
                kinds = {v["kind"] for v in classify(board, visits).values()}
                if "hidden" not in kinds or not kinds.intersection(("quiet","visible")):
                    continue
                assert sha(ROOT/entry["path"]) == entry["sha256"]
                selected.append(dict(id=game["id"], path=entry["path"], sha256=entry["sha256"], ply=ply,
                                     side=side, team=team, version=game[side+"Version"], opening=family,
                                     seed=int(keyed(plan,game["id"],ply,"seed")[:8],16)))
                counts[team] += 1
                opens.add(family)
                used_ids.add(game["id"])
                break
    return selected, dict(scanned)


def main(protocol):
    plan = read(protocol)
    out = ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol,out/"protocol.json")
    parent = ROOT/plan["workerStudy"]
    build = read(parent/"build.json")
    assert sha(ROOT/plan["package"]) == plan["packageSha256"] == build["package"]
    assert build["stockfish"] == sha(ROOT/"reference/assets/stockfish14")
    assert build["binary"] == sha(parent/"brain")
    assert build["script"] == sha(ROOT/"benchmarks/rc1_defense_hazard/elite_replay.py")
    shutil.copy2(parent/"brain", out/"brain")
    cases, scanned = select(plan)
    save(out/"selection.json", dict(cases=cases, examinedTurns=scanned))
    save(out/"build.json", dict(parent=sha(parent/"build.json"),binary=sha(out/"brain"),script=sha(Path(__file__)),
                                protocol=sha(protocol), archive=sha(ROOT/plan["manifest"])))
    with ThreadPoolExecutor(plan["lanes"]) as pool:
        predictions = list(pool.map(lambda c: predict(c,plan,out), cases))
    rows = []
    for c, p in zip(cases,predictions):
        g = read(ROOT/c["path"])
        b, rep = prefix(g,c["ply"])
        options = classify(b,rep,True)
        played = g["frames"][c["ply"]+1]["move"]
        row = dict(**c, historicalMove=played,historical=options[played],menu=options)
        if "choice" in p:
            row.update(rc1Move=p["choice"],rc1=options[p["choice"]],decision=p["trace"][-1])
        else:
            row.update(censored=p["censored"])
        rows.append(row)
    scored = [r for r in rows if "rc1" in r]
    by_team = defaultdict(Counter)
    for r in scored:
        historical, native = (r[k]["kind"]=="hidden" for k in ("historical","rc1"))
        by_team[r["team"]][("both" if native else "historicalOnly") if historical else ("rc1Only" if native else "neither")] += 1
    total = sum(by_team.values(),Counter())
    passed = (len(scored)>=16 and len(by_team)>=3 and total["historicalOnly"]-total["rc1Only"]>=4
              and sum(v["historicalOnly"]>v["rc1Only"] for v in by_team.values())>=3)
    summary = dict(scored=len(scored), selected=len(rows), teams=by_team, totals=total, gatePassed=passed)
    save(out/"report.json",dict(summary=summary,rows=rows))
    print(json.dumps(summary))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
