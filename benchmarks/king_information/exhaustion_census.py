"""Read-only census of the frozen submission's full-game decisions, including all population losses."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, position_key


def main():
    protocol = ROOT/"benchmarks/plans/sketch5-submission-composition-2026-11-13-v1.json"
    plan = read(protocol)
    assert plan["archiveSha256"] == "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
    all_games = []
    totals = Counter()
    for spec in plan["games"]:
        if spec["stage"] != "population":
            continue
        path = ROOT/plan["output"]/spec["id"]/"game"
        assert read(path/"audit.json")["passed"]
        rows = list(map(json.loads,(path/"candidate.jsonl").read_text().splitlines()))
        rep = read(path/"replay.json")
        frames = rep["frames"]
        white = spec["color"] == "white"
        for row in rows:
            assert row["ply"] % 2 == int(not white) and row["ply"] < len(frames)-1
            assert row["move"] == frames[row["ply"]+1]["move"]
            assert row["snapshot"]["size"] == row["currentWorlds"] and row["snapshot"]["endpoint"] == row["ply"]
        lost = rep["result"] == ("0-1" if white else "1-0")
        pending = [r["ply"] for r in rows if not r["currentWorlds"] and not r["enumerationComplete"]]
        empty = [r["ply"] for r in rows if not r["currentWorlds"] and r["enumerationComplete"]]
        emergency = [r["ply"] for r in rows if r["source"]=="emergency"]
        last = rows[-1]
        actual = FowBoard()
        for frame in frames[1:last["ply"]+1]:
            actual.push_uci(frame["move"])
        guard = last.get("kingGuard") or {}
        guard_current = guard.get("completed") and (guard.get("endpoint"), guard.get("digest"))==(last["endpoint"],last["digest"])
        risk = guard.get("counts",{}).get(last["move"]) if guard_current else None
        worlds = [FowBoard(fen) for fen in last["roots"]]
        placement = actual.board_fen()
        seen = any(w.board_fen() == placement for w in worlds)
        king_square = actual.king(not white)
        assert last["move"] in [m.uci() for m in actual.generate_pseudo_legal_moves()]
        actual.push_uci(last["move"])
        attacked = actual.king(white) is not None and actual.is_attacked_by(not white, actual.king(white))
        info = dict(game=spec["id"],side=spec["color"],result=rep["result"],reason=rep["reason"],lost=lost,
                    decisions=len(rows),unfinishedEmpty=pending,finishedEmpty=empty,emergency=emergency,
                    last=dict(ply=last["ply"],source=last["source"],worlds=last["currentWorlds"],
                              coverage=last["snapshot"]["coverage"],roots=len(worlds),truthPlacementInRoots=seen,
                              enemyKingInRoots=any(w.king(not white)==king_square for w in worlds),risk=risk,
                              move=last["move"],actuallyAttackedAfterMove=attacked,
                              finalRecordedPly=len(frames)-1),
                    pins={k:sha(path/k) for k in ("candidate.jsonl","replay.json","audit.json")})
        all_games.append(info)
        totals.update(games=1,decisions=len(rows),unfinishedEmpty=len(pending),finishedEmpty=len(empty),
                      emergencies=len(emergency),gamesEverEmpty=bool(pending or empty),losses=lost)
        if lost:
            totals.update(lossesEverEmpty=bool(pending or empty), lossesEndingEmpty=last["currentWorlds"]==0,
                          lossesNeverEmergency=not emergency, lossesEndingEmergency=last["source"]=="emergency",
                          finalDangerDetected=bool(attacked and risk and risk[1]>0),
                          finalDangerTested=bool(attacked and risk and risk[0]>0),
                          lossesEndingExact=last["snapshot"]["coverage"]=="exact",
                          finalPlacementInRoots=seen)
    assert totals["games"]==72
    save(ROOT/"results/frozen-submission-exhaustion-census-2026-11-14.json",
         dict(protocol=sha(protocol),archive=plan["archiveSha256"],totals=totals,games=all_games))
    print(dict(totals))


if __name__ == "__main__":
    with compute_slot("count zero current boards on the deployed artifact's 72 population games"):
        main()
