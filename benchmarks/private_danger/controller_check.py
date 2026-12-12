"""Cross-check runtime action selection, replay visibility and evaluation budget."""
from pathlib import Path
import json
import math
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.private_danger.predict import Sightings
from benchmarks.private_danger.controller import decide
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot


def main():
    out=ROOT/"results/private-history-action-danger-v1"
    model=read(out/"model.json")["history"]
    diagnostic=read(out/"diagnostic.json")
    unique={}
    decisions=changed=0
    samples=[]
    for game in diagnostic["gameData"]:
        d=ROOT/"results"/game["study"]/game["id"]/"game"
        frames=read(d/"replay.json")["frames"]
        mem=Sightings(game["color"]=="white")
        prior=-1
        expected=game["switches"].get("history",0)
        observed=0
        seen=0
        for line in (d/"candidate.jsonl").read_text().splitlines():
            row=json.loads(line)
            for ply in range(prior+1,row["ply"]+1):
                mem.accept(frames[ply][game["color"]])
            prior=row["ply"]
            start=time.perf_counter()
            note=decide(model,mem,row)
            elapsed=time.perf_counter()-start
            if note:
                assert note["moves"][0]==row["move"]
                assert all(math.isfinite(x) and 0 <= x <= 1 for x in note["predicted"])
                seen+=1
                samples.append(elapsed)
                observed+=note["selection"]!=row["move"]
                for e in game["examples"]:
                    if e["ply"]==row["ply"]:
                        assert e["proposal"]==note["selection"] and e["original"]==row["move"]
                        ix=note["moves"].index(note["selection"])
                        assert e["learned"]==[note["predicted"][0],note["predicted"][ix]]
                        unique[game["id"],row["ply"]]=1
        assert observed==expected
        changed+=observed
        decisions+=seen
    assert len(unique)==sum(len(g["examples"]) for g in diagnostic["gameData"])
    output=dict(executableDecisions=decisions,matchedSwitches=changed,matchedRescueOrHarmExamples=len(unique),
                modelSha=sha(out/"model.json"), medianSeconds=statistics.median(samples),
                p95Seconds=sorted(samples)[int(.95*(len(samples)-1))],
                classifierOnly=True, macArchitecture=__import__("platform").machine())
    save(out/"runtime-replay-check.json",output)
    print(json.dumps(output))


if __name__=="__main__":
    with compute_slot("replay private-danger runtime decisions and time the frozen classifier"):
        main()
