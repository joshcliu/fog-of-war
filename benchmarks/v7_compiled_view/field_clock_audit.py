"""Read the two field arms' observed move costs and their private final decisions."""
from collections import Counter, defaultdict
import gzip
import json
from statistics import median, quantiles

from benchmarks.greek_gift_model.qualify_opening import ROOT, compute_slot, read, save
from benchmarks.v7_compiled_view.terminal_audit import loser_case
from benchmarks.v7_opening_clocks.phase_profile import clocks

FIELD = ROOT / "results/sketch5-v7-compiled-view-field-2026-11-22-v2"


def audit():
    result = read(FIELD / "result.json")
    assert result["stage"] == "match" and result["scores"]["games"] == 288
    groups = defaultdict(list)
    endings = defaultdict(list)
    counts = defaultdict(Counter)
    for spec in read(FIELD / "match-roster.json"):
        arm, side = spec["arm"], spec["color"]
        folder = FIELD / "match" / spec["id"]
        row = read(folder / "audited.json")
        assert row["id"] == spec["id"] and not row["forfeit"]
        with gzip.open(folder / "replay.json.gz", "rt") as f:
            game = json.load(f)
        with gzip.open(folder / (side + ".jsonl.gz"), "rt") as f:
            turns = [json.loads(line) for line in f]
        accepted = clocks(game, side)
        assert len(accepted) == row["acceptedMoves"]
        turns = turns[:len(accepted)]
        assert all(t["move"] == a["move"] for t, a in zip(turns, accepted))
        counts[arm].update(games=1, accepted=len(accepted), missing=len(accepted) - len(turns))
        for i, (t, a) in enumerate(zip(turns, accepted), 1):
            if "beliefSeconds" in t:
                phase = "1-10" if i <= 10 else "11-30" if i <= 30 else "31+"
                groups[arm, phase].append((a["elapsed"], t["beliefSeconds"]))
        if row["points"] == 0:
            endings[arm].append(loser_case(folder, game, turns, spec))

    summary = {}
    for arm in sorted(counts):
        assert counts[arm]["games"] == 144
        final = endings[arm]
        summary[arm] = dict(counts=counts[arm], losses=len(final),
                            visibleAttacker=sum(bool(c["visibleAttackers"]) for c in final),
                            possibleEscape=sum(bool(c["survivingMovesOnRefereeBoard"]) for c in final),
                            normalFinalSearch=sum(c["finalSource"] == "search" for c in final),
                            medianBankAtLoss=median(c["bank"] for c in final))
        for phase in ("1-10", "11-30", "31+"):
            rows = groups[arm, phase]
            belief = [b for _, b in rows]
            summary[arm][phase] = dict(measured=len(rows), medianCharged=median(a for a, _ in rows),
                                       p95Belief=quantiles(belief, n=20, method="inclusive")[-1],
                                       beliefOver5=sum(b > 5 for b in belief))
    save(FIELD / "phase-and-loss-audit.json", dict(
        scope="Descriptive by accepted turn on each arm's own trajectories. Missing phase timings are excluded. Alternative survival is an offline one-reply audit on referee truth.", summary=summary, losses=endings))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    with compute_slot("Audit terminal king attacks and the clock across both field arms"):
        audit()
