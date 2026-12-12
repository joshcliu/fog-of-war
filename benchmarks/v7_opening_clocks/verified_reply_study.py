"""Validate short search on the same live tree that finishes the normal v7 decision."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

from benchmarks.v7_opening_clocks import prepared_reply_study as old
from benchmarks.v7_opening_clocks.build_verified_reply import build
import referee

ROOT = old.ROOT
DESIGN = Path(__file__).resolve().with_name("verified_reply_protocol.json")
PLAN = old.read(DESIGN)
OUT = ROOT / "results" / PLAN["id"]


def argv(brain, seed, log, mode):
    return ["env", "FOGITOS_VERIFIED_REPLY=" + mode, sys.executable, str(Path(old.player.__file__)),
            "--brain", str(OUT / brain), "--role", "candidate", "--engine", str(old.ENGINE),
            "--seed", str(seed), "--metrics", str(log)]


def king_outcomes(board, action):
    board.push(board.parse_uci(action))
    win = board.king(board.turn) is None
    lose = not win and board.is_attacked_by(board.turn, board.king(not board.turn))
    board.pop()
    return win, lose


def game(spec):
    seed, side, rival, mode = spec
    seat = old.SIDE.index(side)
    game_id = f"{mode}-{rival}-{seed}-{side}"
    dest = OUT / "games" / game_id
    dest.mkdir(parents=True)
    focal = argv("probe", seed, dest / "focal.jsonl", mode)
    if rival == "v7":
        opp = argv("pristine", seed + 1000000, dest / "opponent.jsonl", "off")
    else:
        script = "uniform_random.py" if rival == "uniform" else "baseline.py"
        opp = [sys.executable, str(ROOT / "vendor/mit-starter" / script), "--seed", str(seed + 1000000)]
    commands = [opp, focal] if seat else [focal, opp]
    g = referee.run_match(*commands, base=180, increment=2, max_plies=24, match_id=game_id,
                          white_name=rival if seat else "probe", black_name="probe" if seat else rival)
    with gzip.open(dest / "replay.json.gz", "xt") as out:
        json.dump(g, out)
    if g.get("failedSide") or g["result"] == "*":
        return dict(id=game_id, error=g["reason"], failedSide=g.get("failedSide"), rows=[])
    stats = [json.loads(line) for line in (dest / "focal.jsonl").read_text().splitlines()]
    board = referee.FowBoard()
    rows = []
    own_plies = g["frames"][seat+1::2]
    assert len(own_plies)-1 <= len(stats) <= len(own_plies)
    for ply, frame in enumerate(g["frames"][:-1]):
        move = g["frames"][ply + 1]["move"]
        turn = ply // 2 + 1
        if ply % 2 == seat and 3 <= turn <= len(stats):
            assert frame[side] == referee.observation(board, not seat)
            row = stats[turn-1]
            assert row["move"] == move and abs(row["bank"] - frame["clocks"][seat]) < .0001
            first, second = (row.get(k) for k in ("verifyFirst", "verifySecond"))
            prepared = row.get("priorChoice")
            new_view = frame[side] != g["frames"][ply-1][side]
            stable = first is not None and first == second
            available = bool(prepared and row["priorUnique"] and row["priorUpdates"] > 0 and not new_view)
            verified = row.get("verifyAccepted", False)
            if row["decisionSource"] == "search":
                assert verified == (stable and available and prepared == second)
            else:
                assert not verified
            alternatives = {"previous": prepared if available else None,
                            "freshOnly": second if stable else None,
                            "verified": prepared if verified else None}
            legal = {m.uci() for m in referee.fow_moves(board)}
            native_wins, native_loses = king_outcomes(board, move)
            options = {}
            for name, action in alternatives.items():
                if action is not None:
                    assert action in legal
                    win, lose = king_outcomes(board, action)
                    options[name] = dict(choice=action, agrees=action==move,
                                         newLoss=lose and not native_loses, missedWin=native_wins and not win)
            nominal = row.get("searchSeconds", 0) - row.get("constructionSeconds", 0) - row.get("verifyTime", 0)
            charged = frame["clocks"][seat]+2-g["frames"][ply+1]["clocks"][seat]
            rows.append(dict(id=game_id, rival=rival, side=side, turn=turn, native=move, source=row["decisionSource"],
                             unchanged=not new_view, options=options, remaining=nominal if verified else None,
                             spent=row.get("verifySpent",0.), earned=row.get("verifyEarned",0.), elapsed=charged))
        board.push(board.parse_uci(move))
    result = dict(id=game_id, missingFinal=len(own_plies)-len(stats), rows=rows)
    old.save(dest / "decisions.json",result)
    print(game_id, len(rows), flush=True)
    return result


def summarize(rows, rule):
    uses = [(r, r["options"][rule]) for r in rows if rule in r["options"]]
    return dict(decisions=len(uses), games=len({r["id"] for r,_ in uses}), agrees=sum(d["agrees"] for _,d in uses),
                newLoss=sum(d["newLoss"] for _,d in uses), missedWin=sum(d["missedWin"] for _,d in uses),
                rivals={o:sum(r["rival"]==o for r,_ in uses) for o in ("v7","capture","uniform")})


def main():
    OUT.mkdir(exist_ok=False)
    old.save(OUT / "protocol.json", PLAN)
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(old.MODEL),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"), FOW_PRIOR_PYTHON=sys.executable,
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    pins = build(OUT, PLAN)
    old.save(OUT/"build.json", dict(**pins, protocol=old.hash_file(DESIGN),
                                    builder=old.hash_file(Path(__file__).with_name("build_verified_reply.py")),
                                    runner=old.hash_file(Path(__file__))))
    with patch.object(old,"OUT",OUT):
        old.parity()
    roster = [(seed,side,rival,"shadow") for seed in PLAN["seeds"] for side in old.SIDE
              for rival in ("v7","capture","uniform")]
    roster.sort(key=lambda s:sha256(repr(s).encode()).hexdigest())
    old.save(OUT/"roster.json",roster)
    with ThreadPoolExecutor(max_workers=2) as pool:
        games = list(pool.map(game,roster))
    rows = [r for g in games for r in g["rows"] if r["source"]=="search"]
    report = {k:summarize(rows,k) for k in ("previous","freshOnly","verified")}
    uses = [r for r in rows if "verified" in r["options"]]
    saved = median(r["remaining"] for r in uses) if uses else 0
    v = report["verified"]
    errors = [g for g in games if "error" in g]
    passed = (not errors and len(games)==24 and v["decisions"]>=24 and v["games"]>=10 and min(v["rivals"].values())>0
              and v["agrees"]>=.90*v["decisions"] and v["newLoss"]==0 and v["missedWin"]==0 and saved>=.45)
    result = dict(report=report, normal=len(rows), allDecisions=sum(len(g["rows"]) for g in games),
                  missingFinal=sum(g.get("missingFinal",0) for g in games), games=len(games),
                  errors=errors, medianRemaining=saved, advance=passed)
    old.save(OUT/"result.json",result)
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    with old.compute_slot("Qualify a short verification search across three opening opponents"):
        main()
