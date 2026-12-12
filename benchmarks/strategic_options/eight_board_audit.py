"""Measure the decision a saved eight-board plan would supply on actual Linux deadline cases."""
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.anytime_history import COMPLETE, representatives
from benchmarks.strategic_options.history_plans import root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, sha


def main():
    gate = ROOT/"results/sketch5-private-reply-throughput-2026-11-17-rc1/linux-private-transfer.json"
    inputs = ROOT/"results/local-fresh-reply-plans-2026-11-17-v1/private-fixtures.json"
    evidence = ROOT/"results/local-anytime-history-plans-2026-11-17-v1"
    engine = Options(ROOT/"results/local-history-reply-throughput-2026-11-17-v1/reply-throughput.so", *model_paths())
    rows = []
    for case, linux in zip(read(inputs), read(gate)["decisions"], strict=True):
        row, views = case["row"], case["views"]
        assert (row["ply"],case["opening"],case["side"]) == (linux["ply"],linux["opening"],linux["side"])
        white = case["side"]=="white"
        history = tracker(white)
        for view in views:
            history.observe(view)
        boards, weights = representatives(row["roots"], root_weights(history,row["roots"]), white)
        choice, _ = weighted_solver(engine, weights).decide(dict(row,roots=boards), views[-1], monotonic()+8.)
        rows.append(dict(game=case["game"], ply=row["ply"], native=row["move"], reference=case["referenceMove"],
                         eight=choice["move"], reason=choice["reason"], complete=choice["reason"] in COMPLETE,
                         linuxDeadline=linux["reason"]=="deadline"))
    stats = {}
    for label, subset in (("all",rows), ("linuxDeadline",[r for r in rows if r["linuxDeadline"]])):
        stats[label] = dict(n=len(subset), eightComplete=sum(r["complete"] for r in subset),
                            eightAgrees=sum(r["eight"]==r["reference"] for r in subset),
                            nativeAgrees=sum(r["native"]==r["reference"] for r in subset),
                            desiredChanges=sum(r["native"]!=r["reference"] for r in subset),
                            desiredChangesMatched=sum(r["native"]!=r["reference"]==r["eight"] for r in subset))
    write_new(evidence/"eight-board-only.json",dict(stats=stats, rows=rows, pins={str(p.relative_to(ROOT)):sha(p)
              for p in (gate,inputs,Path(__file__))}))
    print(stats)


if __name__=="__main__":
    with compute_slot("extract fixed-work eight-board policies on known Linux deadline cases"):
        main()
