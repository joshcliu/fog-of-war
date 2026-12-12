"""Did the original wide player see the particular piece that could take its king?"""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_support.playing_audit import grade_seat
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha


def main():
    folder = ROOT/"results/sketch5-wide-refine-confirm-2026-11-17-v1"
    independent = read(folder/"independent-review.json")
    assert independent["points"]==44 and independent["forfeits"]==0
    counts = {"wide":Counter(),"v5":Counter()}
    cases = []
    for spec in read(folder/"protocol.json")["games"]:
        if spec["stage"] != "population":
            continue
        root = folder/"wide"/spec["id"]/"game"
        game, replay = read(root/"summary.json"), read(root/"replay.json")
        assert read(root/"audit.json")["passed"]
        if game["reason"] != "King capturable":
            continue
        loses = game["score"]==0
        label,role = ("wide","candidate") if loses else ("v5","opponent")
        color = spec["color"] if loses else ("black" if spec["color"]=="white" else "white")
        _,_,end = grade_seat(dict(spec,color=color),replay,metrics(root/(role+".jsonl")),dict(game,score=0))
        coverage = end["attackerCoverage"]
        exp = end["exposure"]
        cs = counts[label]
        cs["losses"] += 1
        cs["avoidable"] += bool(exp["safeAlternatives"])
        cs["empty"] += end["worlds"]==0
        cs["withComparableRoots"] += coverage["compatible"]>0
        cs["actualAttackerRepresented"] += coverage["sameAttacker"]>0
        cs["actualEnemyKingRepresented"] += coverage["enemyKing"]>0
        cs["kingPresentAttackerMissing"] += coverage["enemyKing"]>0 and coverage["sameAttacker"]==0
        cs["kingAndAttackerInOneBoard"] += coverage["both"]>0
        cs["anyDangerRepresented"] += exp["playedDangerDraws"]>0
        cs["knownToGuard"] += bool(end["guard"] and end["guard"][1]>0)
        cs["lowerRiskSafeAlternative"] += bool(exp["lowestRiskActuallySafe"] and exp["minimumDangerDraws"]<exp["playedDangerDraws"])
        cases.append(dict(id=spec["id"],folder=str(root.relative_to(ROOT)),arm=label,decision=end))
    target=folder/"terminal-attacker-coverage.json"
    result=dict(counts=counts,cases=cases,source=sha(Path(__file__)),evaluator=sha(Path(__file__).with_name("playing_audit.py")),
                notes="Conditions on realized loss positions, which differ across opponents. The exact attacking piece is matched by type and square after the move on a compatible board. A represented attacker need not be likely or identified by the player. The referee adjudicates a capturable king before another move is sent.")
    save(target,result)
    print(counts)


if __name__=="__main__":
    with compute_slot("match realized terminal attackers against both original search-width samples"):
        main()
