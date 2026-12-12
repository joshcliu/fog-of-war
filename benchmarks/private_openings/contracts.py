"""Check the live hook on both actual private input streams across 72 games."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from benchmarks.private_openings.study import decisions
from benchmarks.private_openings.wire import with_openings
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot


class HistoricalController:
    """Echo the logged own move so we can test the hook on a genuine known history."""
    def __init__(self, side):
        self.side = side
        self.history = SimpleNamespace(ply=-1)
        self.strategy = SimpleNamespace(_policies=[])

    def play(self, observations, clock, increment, fixed_iterations=None):
        self.history.ply += len(observations)
        chosen = self.strategy._policies[0].pre_move(SimpleNamespace(own_legal_moves=self.legal))
        self.proposal = chosen.uci() if chosen else None
        if chosen:
            filtered = [m for m in self.legal if m != chosen]
            assert self.strategy._policies[0].pre_move(SimpleNamespace(own_legal_moves=filtered)) is None
        return self.recorded, dict(ply=self.history.ply)


def run():
    table = read(ROOT / "benchmarks/private_openings/opening-table-v1.json")
    proto = read(ROOT / "benchmarks/plans/local-submission-material-history-2026-11-13-v1.json")
    wrapped = with_openings(HistoricalController, table)
    cases = sides = matching = expected = 0
    for folder in proto["gameFolders"]:
        path = ROOT / folder / "replay.json"
        assert sha(path) == proto["hashes"][str(path.relative_to(ROOT))]
        frames = read(path)["frames"]
        expected += min(8, len(frames)-1)
        for side in ("white", "black"):
            sides += 1
            actor = wrapped(side == "white")
            previous = -1
            for ply,key,legal,move,_,_ in decisions(frames, side):
                actor.legal = [chess.Move.from_uci(m) for m in legal]
                actor.recorded = chess.Move.from_uci(move)
                views = [frame[side] for frame in frames[previous+1:ply+1]]
                _, row = actor.play(views, 180., 2.)
                recommendation = table.get(key, {}).get("move")
                assert row["privateOpening"] == dict(key=key, suggested=recommendation)
                assert actor.proposal == recommendation
                if recommendation:
                    matching += 1
                previous = ply
                cases += 1
            if len(frames) > previous+3:
                actor.play([frame[side] for frame in frames[previous+1:previous+3]], 180., 2.)
                assert actor.history.ply >= 8 and actor.proposal is None and actor.opening_policy.attempt is None
    assert cases == expected and sides == 144 and matching > 0, (cases, expected, sides, matching)
    return dict(realPrivateSeats=sides, turnsCompared=cases, matchingEntries=matching,
                illegalRecommendationsRejected=True, afterOpeningDisabled=True)


if __name__ == "__main__":
    with compute_slot("private opening native hook transcript contracts"):
        report = run()
        save(ROOT / "results/local-private-opening-policy-2026-11-14-v2/hook-contracts.json", report)
        print(report)
