"""Recount the prepared-reply pilot from its unmodified referee frames and engine receipts."""
from collections import Counter
import gzip
import json
from statistics import median

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save
from benchmarks.v7_opening_clocks.phase_profile import clocks
from referee import FowBoard, fow_moves, observation


def allows_king_capture(board, action):
    position = board.copy(stack=False)
    position.push(position.parse_uci(action))
    target = position.king(not position.turn)
    return any(move.to_square == target for move in fow_moves(position))


def audit_game(directory, side):
    with gzip.open(directory / "replay.json.gz", "rt") as stream:
        replay = json.load(stream)
    assert replay["id"] == directory.name and not replay.get("failedSide")
    frames = replay["frames"]
    native = [json.loads(line) for line in (directory / "focal.jsonl").read_text().splitlines()]
    charges = clocks(replay, side)
    assert len(charges) == len(native)
    diagnostics = read(directory / "diagnostic.json")
    assert len(diagnostics) == max(0, len(charges) - 2)
    rows = []
    board = FowBoard()
    for ply, frame in enumerate(frames[:-1]):
        played = frames[ply + 1]["move"]
        if board.turn == (side == "white"):
            receipt, charge = native[ply // 2], charges[ply // 2]
            assert frame[side] == observation(board, board.turn)
            assert charge["move"] == played == receipt["move"]
            assert abs(charge["bank"] - receipt["bank"]) < 0.0001
            if ply // 2 >= 2:
                diagnostic = diagnostics[ply // 2 - 2]
                prior = receipt.get("priorChoice")
                quiet = frame[side] == frames[ply - 1][side]
                trust = bool(prior and quiet and receipt["priorMass"] >= 0.90
                             and receipt["priorUpdates"] >= 8 and receipt["priorUnique"])
                if prior:
                    assert prior in {m.uci() for m in fow_moves(board)}
                new_loss = bool(prior and allows_king_capture(board, prior) and not allows_king_capture(board, played))
                assert (trust, new_loss, prior, played, quiet) == (
                    diagnostic["trusted"], diagnostic["newImmediateLoss"], diagnostic["prior"],
                    diagnostic["native"], diagnostic["unchanged"])
                rows.append(dict(game=directory.name, ply=ply, prior=prior, played=played, trusted=trust,
                                 newLoss=new_loss, policy=receipt.get("strategy", {}), exactBoards=receipt.get("positions"),
                                 priorMass=receipt.get("priorMass"), visits=receipt.get("priorVisits"),
                                 updates=receipt.get("priorUpdates"), clock=charge["bank"], elapsed=charge["elapsed"]))
        board.push(board.parse_uci(played))
    return rows


def main():
    design = ROOT / "benchmarks/v7_opening_clocks/prepared_reply_protocol.json"
    plan = read(design)
    out = ROOT / "results" / plan["id"]
    release = read(ROOT / "submission/selected/current.json")
    build = read(out / "build.json")
    assert hash_file(design) == build["protocol"] == hash_file(out / "protocol.json")
    assert hash_file(ROOT / release["archive"]) == build["archive"]
    for artifact in ("probe", "pristine"):
        assert hash_file(out / artifact) == build[artifact]
    assert {r["side"] for r in read(out / "parity.json")} == {"white","black"}
    rows = []
    origins = set()
    for seed in plan["seeds"]:
        for opponent in ("v7", "uniform"):
            for side in ("white", "black"):
                game = f"{opponent}-{seed}-{side}"
                rows.extend(audit_game(out / "games" / game, side))
                origins.add(game)
    assert origins == {p.name for p in (out / "games").iterdir() if p.is_dir()}
    trusted = [row for row in rows if row["trusted"]]
    available = [row for row in rows if row["prior"]]
    agreement = sum(r["prior"] == r["played"] for r in trusted)
    summary = read(out / "result.json")
    totals = dict(turns=len(rows), found=len(available), trusted=len(trusted),
                  foundAgrees=sum(r["prior"] == r["played"] for r in available),
                  trustedGames=len({r["game"] for r in trusted}), agrees=agreement,
                  finalPolicyIncludes=sum(r["policy"].get(r["prior"], 0) > 0 for r in trusted),
                  newImmediateLosses=sum(r["newLoss"] for r in trusted))
    assert all(summary["all"][key] == value for key, value in totals.items())
    by_opp = Counter(row["game"].split("-")[0] for row in trusted)
    advance = bool(len(trusted) >= 20 and totals["trustedGames"] >= 8 and len(by_opp) == 2
                   and agreement >= .9 * len(trusted) and totals["newImmediateLosses"] == 0)
    assert advance == summary["advance"]
    misses = [r for r in trusted if r["prior"] != r["played"]]
    report = dict(games=len(origins), totals=totals, gatePassed=advance,
                  trustedMedianElapsed=median(r["elapsed"] for r in trusted) if trusted else None,
                  changedDecisions=misses)
    save(out / "independent-audit.json", report)
    print(json.dumps(totals))


if __name__ == "__main__":
    with compute_slot("Independently replay the opening prepared-reply diagnostic"):
        main()
