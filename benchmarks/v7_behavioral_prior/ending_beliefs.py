"""Replay the three ordinary-search losers from the paired ending audit using only private inputs."""
import gzip
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from benchmarks.greek_gift_model.prepare_defense import compute_slot, hash_file, read, save
from benchmarks.v7_behavioral_prior.field_review import OUT
from benchmarks.v7_opening_clocks import terminal_beliefs as exact


def main():
    dest = OUT/"ending-beliefs"
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        source = exact.ORIGINAL.read_text()
        assert source.count("250000") == 1
        adapted = tmp/"capacity.cpp"
        adapted.write_text(source.replace("250000", "2000000"))
        with patch.object(exact, "ORIGINAL", adapted):
            exe, cpp_hash = exact.build(tmp)
        cases = {}
        for r in read(OUT/"two-matched-endings.json")["rows"]:
            gid, side = r["game"], r["side"]
            folder = OUT/"match"/gid
            if r["trace"]["decisionSource"] != "search":
                cases[gid] = dict(excluded="terminal fallback")
                continue
            with gzip.open(folder/(side+".jsonl.gz"), "rt") as stream:
                trace = [json.loads(line) for line in stream]
            if any(t.get("overflowUpdates", 0) or t["decisionSource"] != "search" for t in trace):
                cases[gid] = dict(excluded="earlier compression or incomplete turn")
                continue
            audit = exact.inspect(folder, side, trace, len(trace)-2, exe)
            cases[gid] = dict(side=side, audit=audit, replay=hash_file(folder/"replay.json.gz"),
                              trace=hash_file(folder/(side+".jsonl.gz")))
        save(dest/"result.json", dict(kernel=cpp_hash, frozenBelief=hash_file(exact.SOURCE/"belief.cpp"),
             cap=2000000, cases=cases, method="No sampling. Count-check every accepted own turn. Referee placement joins after the counts for each move are computed, for validation only."))
        for gid, value in cases.items():
            if "audit" in value:
                r=value["audit"]["loss"]
                print(gid, r["move"],r["pool"],r["danger"],r["minDanger"],r["safeMoves"],r["safePolicyMass"],flush=True)


if __name__=="__main__":
    with compute_slot("Recover all boards in three fresh searched terminal positions"):
        main()
