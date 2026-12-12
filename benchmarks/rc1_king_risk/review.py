"""Verify the sealed reads against historic Linux traces before scoring the games."""
from collections import defaultdict
import json
import gzip
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import sha, save
from benchmarks.rc1_view_forecast.study import read

ID = "sketch5-rc1-king-risk-2026-11-19-v1"
OUT = ROOT/"results"/ID
FIRST = ROOT/"results/sketch5-rc1-escape-action-forks-2026-11-19-v1"
LAST = ROOT/"results/sketch5-rc1-escape-action-forks-completion-2026-11-19-v2"
DEST = ROOT/"results/local-rc1-king-risk-review-2026-11-19-v1"


def original_files(case, branch, name):
    files = [d/"pairs"/case/branch/name for d in (FIRST, LAST)]
    return [f for f in files if f.is_file()]


def review():
    seal = read(OUT/"sealed.json")
    assert seal["receipts"] == sha(OUT/"receipts.jsonl")
    receipts = [json.loads(line) for line in (OUT/"receipts.jsonl").read_text().splitlines()]
    assert len(receipts) == len({r["id"] for r in receipts}) == seal["cases"] == 54
    by_game = {r["id"]:r for r in receipts}
    certificates = {r["game"]:r for r in read(ROOT/"results/local-rc1-first-escape-exposures-2026-11-19.json")["cases"]}
    inspected = []
    for c in read(FIRST/"selection.json")["cases"]:
        game = c["game"]; side = c["side"]
        f = OUT/"decisions"/game/"sealed.json"
        assert by_game[game]["ok"] and sha(f) == by_game[game]["hash"]
        r = read(f); cert = certificates[game]
        assert cert["original"] == c["risk"] and cert["chosen"] == c["escape"]
        assert r["risk"]["fullWorlds"] == cert["worlds"] == r["escape"]["fullWorlds"]
        assert r["risk"]["fullExposed"] == cert["originalExposedWorlds"] and r["escape"]["fullExposed"] == cert["escapeExposedWorlds"] == 0
        traces = [read(path)[side] for b in ("escape", "risk") for path in original_files(game,b,"prefix.json")]
        reconstruction = LAST/"preflight"/(game+"-risk")/"reconstructed.json"
        if reconstruction.is_file():
            traces.append(read(reconstruction)["prefixes"][side])
        assert len(traces) == 2 and max(map(len,traces)) == len(r["trace"])
        for trace in traces:
            assert all(x == y for x,y in zip(r["trace"],trace)), (game,"Linux prefix diverged")
        inspected.append(dict(game=game, seed=c["seed"], native=c["risk"], escapeMove=c["escape"], forecast=sha(f),
                              **{k:r[k] for k in ("switch","unforced","eligible","risk","escape")}))
    # Only after every forecast, exact census and historical tree signature has passed.
    for r in inspected:
        for branch in ("risk","escape"):
            files = original_files(r["game"],branch,"score.json")
            if files:
                assert len(files)==1
                score = read(files[0])
            else:
                score = read(LAST/"preflight"/(r["game"]+"-"+branch)/"reconstructed.json")["score"]
            replay, = original_files(r["game"],branch,"replay.json.gz")
            with gzip.open(replay,"rt") as stream:
                played = json.load(stream)
            assert score["ok"] and not score["failed"] and not played.get("failedSide")
            assert score["result"] == played["result"] and played["result"] in ("1-0","0-1","1/2-1/2")
            points = .5 if played["result"]=="1/2-1/2" else float((played["result"]=="1-0") == r["game"].endswith("-white"))
            assert score["points"] == points
            r[branch+"Points"] = points
        r["gain"] = r["escapePoints"]-r["riskPoints"]
    assert sum(r["riskPoints"] for r in inspected)==26.5 and sum(r["escapePoints"] for r in inspected)==20
    def aggregate(selected):
        switched = [r for r in inspected if selected(r)]
        delta = sum(r["gain"] for r in switched)
        cluster = defaultdict(list)
        for r in inspected:
            cluster[r["seed"]].append(r["gain"] if selected(r) else 0.)
        groups = list(cluster.values())
        rng = random.Random(12194873)
        boot = []
        for _ in range(10000):
            batch = rng.choices(groups,k=len(groups))
            boot.append(sum(map(sum,batch))/sum(map(len,batch)))
        boot.sort()
        return dict(points=26.5+delta, deltaPoints=delta, changed=len(switched), families=len({r["seed"] for r in switched}),
                    winsFromLoss=sum(r["riskPoints"]==0 and r["escapePoints"]==1 for r in switched),
                    lossesFromWin=sum(r["riskPoints"]==1 and r["escapePoints"]==0 for r in switched),
                    better=sum(r["gain"]>0 for r in switched), worse=sum(r["gain"]<0 for r in switched),
                    paired95=[boot[249],boot[9749]], examples=[r["game"] for r in switched])
    strict = aggregate(lambda r:r["switch"])
    def prefer(r,field):
        return all(field in r[b] for b in ("risk","escape")) and r["escape"][field] > r["risk"][field]+1e-9
    summary = dict(cases=len(inspected), verifiedPrivateDecisions=sum(len(read(OUT/"decisions"/r["game"]/"sealed.json")["trace"]) for r in inspected),
                   nativePoints=26.5, alwaysEscape=20, eligible=sum(r["eligible"] for r in inspected),
                   noExposedSearchRoots=sum(r["risk"]["exposedRoots"]==0 for r in inspected),
                   exposedWithZeroSearchMass=sum(r["risk"]["exposedRoots"]>0 and r["risk"].get("searchExposure")==0 for r in inspected),
                   raw=aggregate(lambda r:prefer(r,"nativeValue")), adjusted=aggregate(lambda r:prefer(r,"adjustedValue")),
                   correctionOnly=strict, advance=strict["families"]>=10 and strict["deltaPoints"]>=3 and strict["paired95"][0]>0)
    DEST.mkdir(exist_ok=False)
    save(DEST/"cases.json",inspected);save(DEST/"summary.json",summary)
    print(json.dumps({k:v if not isinstance(v,dict) else {a:b for a,b in v.items() if a!="examples"} for k,v in summary.items()}))


if __name__ == "__main__":
    review()
