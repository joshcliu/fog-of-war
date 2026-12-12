"""Replay the private policies' complete frozen-opponent tournament and characterize losses."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as audit_startups
from benchmarks.selfplay_foundation.audit_wire import audit_game
from benchmarks.submission_composition.study import read, sha


def review(plan):
    folder = ROOT / plan["output"]
    assert read(folder / "protocol.json") == plan
    pins = {**plan["hashes"], **plan["remoteHashes"]}
    available = {name: digest for name, digest in pins.items() if (ROOT / name).is_file()}
    assert all(sha(ROOT / name) == digest for name, digest in available.items())
    report = read(folder / "result.json")
    games = plan["games"]
    assert len(games) == len(set(game["id"] for game in games)) == report["completed"]
    points = defaultdict(lambda: defaultdict(Counter))
    totals = Counter()
    losses = defaultdict(Counter)
    for game in games:
        source = folder / game["id"]
        assert read(source / "execution.json")["returncode"] == 0
        side = game["white"]
        candidate, opponent = game["candidate"], game["opponent"]
        data = source / "game"
        replay = read(data / "replay.json")
        player = "white" if side else "black"
        log = (data / "student.jsonl").read_text()
        excerpt = replay["privateDiagnostics"][player]
        assert excerpt.strip() and (log.startswith(excerpt) or log.endswith(excerpt))
        replay["privateDiagnostics"][player] = log
        measured = audit_game(replay, side, pins[plan["models"][candidate]],
                              read(data / "isolation.json"), memory_gib=8)
        expected = [f["move"] for f in replay["frames"][2 if side else 1::2]]
        native = [json.loads(s)["move"] for s in (data / "opponent.jsonl").read_text().splitlines()]
        assert expected == native
        assert {**measured, "nativeDecisions": len(native)} == read(data / "audit.json")
        score = read(data / "score.json")
        assert score["game"] == game and measured["score"] == score["points"]
        assert not score["failedSide"] and replay["timeControl"]["incrementSeconds"] == 2
        points[opponent][candidate].update(points=score["points"], games=1)
        totals.update(plies=measured["plies"], privateDecisions=measured["privateDecisions"])
        if score["points"] == 0:
            counts = losses[candidate]
            counts["losses"] += 1
            evidence = measured["lastMoveEvidence"]
            if evidence:
                assert ((measured["plies"] - 1) % 2 == 0) == side
                counts["kingCapturable"] += 1
                counts["attackerVisible"] += bool(evidence["captorVisibleBeforeDecision"])
                counts["attackProvableFromPrivateView"] += bool(evidence["attackCertifiedByPrivateViewAfterOwnMove"])
                counts["alternativeSafeOnActualBoard"] += bool(evidence["postDecisionTruthKingSafeAlternatives"])
    assert points == report["points"]
    starts = audit_startups(sorted(folder.glob("*/game/admission.jsonl")), plan["startupSlots"])
    assert starts == report["startupAudit"] and starts["initializations"] == 2 * len(games)
    return dict(games=len(games), points=points, losses=losses, totals=totals,
                localPinsVerified=len(available), registeredPins=len(pins), failures=0,
                startReceipts=starts["initializations"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    protocol = read(args.plan)
    with compute_slot("private-policy-anchor-independent-review"):
        summary = review(protocol)
        target = ROOT / protocol["output"] / "independent-review.json"
        if target.exists():
            assert read(target) == summary
        else:
            with target.open("x") as output:
                json.dump(summary, output, indent=2)
                output.write("\n")
        print(json.dumps(summary))
