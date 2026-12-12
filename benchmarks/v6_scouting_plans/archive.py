"""Seal both planners' choices on existing private forks before grading terminal pairs."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import statistics
import time

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_contingent_escape.fork_panel import grade, read
from benchmarks.v6_scouting_plans.decision import decide

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/"results"


def run():
    out = DATA/"local-v6-scouting-plans-2026-11-21-v1"
    roster = read(DATA/"local-v6-contingent-escape-panel-2026-11-21-v1"/"sealed-choices.json")
    fields = ("folder","cohort","side","seeds","decisionHash")
    jobs = [{k:r[k] for k in fields} for r in roster]
    assert len(jobs)==216
    def predict(entry):
        p = ROOT/entry["folder"]/"decision.json"
        assert hashlib.sha256(p.read_bytes()).hexdigest()==entry["decisionHash"]
        d = read(p)
        t = time.monotonic()
        result = decide(d["weightedSearchRoots"],d["row"],out/"planner",ROOT/"reference/assets/stockfish14",t+2)
        return dict(entry, **result, elapsed=time.monotonic()-t)
    with ThreadPoolExecutor(max_workers=3) as pool:
        choices = list(pool.map(predict,jobs))
    sealed = out/"archived-choices.json"
    with sealed.open("x") as f: json.dump(choices,f)
    points = Counter()
    distinct = Counter()
    failures = []
    examples = []
    for c in read(sealed):
        row = grade(dict(c,switch=bool(c["informed"])))
        failures += row["failures"]
        idx = [0,c["shared"],c["informed"]]
        for pair in row["pairs"]:
            for i,arm in zip(idx,("native","shared","informed"),strict=True):
                points[arm]+=pair[i]
        if c["informed"]!=c["shared"]:
            examples.append(dict(folder=c["folder"],moves=c["moves"],shared=c["shared"],
                                 informed=c["informed"],pairs=row["pairs"]))
        if c["status"]=="complete":
            for m in c["moves"]:
                d=c["table"][m]
                distinct["branches"]+=1
                distinct["moreViewGroups"]+=d["observationPairs"]>d["legalMenus"]
                distinct["differentOptimalValue"]+=d["informed"]-d["shared"]>1e-6
    summary=dict(origins=len(choices),pairedFutures=len(choices)*4,status=Counter(c["status"] for c in choices),
                 points=points,switchedFromNative={a:sum(c[a] for c in choices) for a in ("shared","informed")},
                 changedAgainstEachOther=len(examples),observations=distinct,examples=examples,failures=failures,
                 elapsedMedian=statistics.median(c["elapsed"] for c in choices),
                 sealedSHA256=hashlib.sha256(sealed.read_bytes()).hexdigest())
    with (out/"archive-summary.json").open("x") as f:json.dump(summary,f,indent=2)
    print(json.dumps({k:v for k,v in summary.items() if k!="examples"}),flush=True)


if __name__=="__main__":
    with compute_slot("Grade scouting plans on completed private forks"):
        run()
