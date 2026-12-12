"""Independently score private king histograms against the closed referee games."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-private-king-census-2026-11-14-rc1"
OUT = ROOT / "results" / ID


def score(counts, square):
    n = sum(counts.values())
    return 1 + sum((k/n)**2 for k in counts.values()) - 2 * counts[square]/n


def histogram(data):
    counts = Counter({int(k):v for k, v in data.items()})
    assert all(0 <= sq < 64 and type(n) is int and n > 0 for sq,n in counts.items())
    return counts


def analyze(spec):
    folder = OUT / spec["id"] / "game"
    assert read(folder / "audit.json")["passed"]
    results = read(folder / "summary.json")
    assert results["failure"] is None
    frames = read(folder / "replay.json")["frames"]
    rows = [json.loads(line) for line in (folder/"candidate.jsonl").read_text().splitlines()]
    white = spec["color"] == "white"
    actor = spec["color"]
    king = "k" if white else "K"
    game = FowBoard()
    by_ply = {r["ply"]:r for r in rows}
    assert len(by_ply) == len(rows)
    counts, errors = Counter(), Counter()
    examples, absent, elapsed = [], [], []
    for ply, frame in enumerate(frames):
        assert frame["ply"] == ply and observation(game,white) == frame[actor]
        row = by_ply.get(ply)
        if row:
            assert frames[ply+1]["move"] == row["move"] and game.turn == white
            view = frame[actor]
            square = game.king(not white)
            counts["decisions"] += 1
            hidden = view[square] == "?"
            counts["hiddenDecisions"] += hidden
            counts["zeroBeliefDecisions"] += row["currentWorlds"] == 0
            g = row.get("kingGuard") or {}
            census = row.get("privateKingCensus")
            assert bool(census) == bool(g.get("completed")), (spec["id"],ply)
            if census:
                counts["completedCensuses"] += 1
                a,b = (histogram(census[n]) for n in ("halfA","halfB"))
                broad = a+b
                n = census["sampleSize"]
                assert n == g["worlds"] == min(1000,row["currentWorlds"]) == sum(broad.values())
                assert sum(a.values()) == (n+1)//2 and sum(b.values()) == n//2
                assert (g["digest"],g["endpoint"]) == (row["digest"],row["endpoint"])
                assert all(view[s] in (king,"?") for s in broad)
                if king in view:
                    assert set(broad) == {view.index(king)}
                elapsed.append(census["seconds"])
                if hidden:
                    counts["hiddenWithCensus"] += 1
                    full = row["currentWorlds"] == n
                    if square not in broad:
                        counts["missingFromAllRetained" if full else "absentFromBroadSample"] += 1
                        counts["missingFromExactCompleteBelief"] += full and row["snapshot"]["coverage"]=="exact"
                        if len(absent)<3:
                            absent.append(dict(ply=ply,square=chess.square_name(square),worlds=row["currentWorlds"],
                                               coverage=row["snapshot"]["coverage"],fullRetained=full))
                    if b:
                        counts["hiddenWithHalves"] += 1
                        errors["halvesDisagree"] += .5*sum(abs(a[s]/sum(a.values()) - b[s]/sum(b.values())) for s in a.keys()|b.keys())
                    roots = Counter()
                    if row["source"] == "search":
                        for fen in row["roots"]:
                            world = FowBoard(fen)
                            if world.turn==white and observation(world,white)==view:
                                roots[world.king(not white)] += 1
                    if roots:
                        counts["hiddenCompared"] += 1
                        x,y = square in roots,square in broad
                        counts["smallMissing"] += not x
                        counts["broadMissing"] += not y
                        counts["bothMissing"] += not (x or y)
                        counts["regained"] += y and not x
                        counts["lost"] += x and not y
                        errors["small"] += score(roots,square)
                        errors["broad"] += score(broad,square)
                        if not x and y and len(examples)<3:
                            examples.append(dict(ply=ply,square=chess.square_name(square),broadCount=broad[square],
                                                 sample=n,roots=sum(roots.values()),move=row["move"],worlds=row["currentWorlds"]))
        if ply+1<len(frames):
            game.push_uci(frames[ply+1]["move"])
    return dict(game=spec["id"],stage=spec["stage"],seed=spec["seed"],score=results["score"],counts=counts,errors=errors,
                seconds=elapsed,examples=examples,absent=absent,trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"))


def main():
    plan=read(OUT/"protocol.json")
    gate=read(OUT/"gate.json")
    assert gate["completed"] and not read(OUT/"terminal.json")["failed"]
    with ProcessPoolExecutor(8) as pool:
        games=list(pool.map(analyze,plan["games"]))
    normal=[r for r in games if r["stage"]=="population"]
    counts=sum((Counter(r["counts"]) for r in normal),Counter())
    families=defaultdict(list)
    for r in normal:
        n=r["counts"]["hiddenCompared"]
        if n:
            families[r["seed"]].append({name:r["errors"][name]/n for name in ("small","broad")})
    assert len(families)==12 and all(len(pair)==2 for pair in families.values())
    rates=np.array([[[row["small"],row["broad"]] for row in pair] for pair in families.values()]).mean(axis=1)
    diff=rates[:,0]-rates[:,1]
    interval=np.quantile(np.random.default_rng(114390001).choice(diff,size=(10000,12)).mean(axis=1),[.025,.975])
    times=[s for row in normal for s in row["seconds"]]
    report=dict(archiveSha256=gate["archiveSha256"],closedGames=len(games),normalGames=len(normal),scores=gate["results"],
                counts=counts,smallBrier=np.mean(rates[:,0]),broadBrier=np.mean(rates[:,1]),paired95=interval.tolist(),
                splitHalfMeanTotalVariation=sum(r["errors"]["halvesDisagree"] for r in normal)/counts["hiddenWithHalves"],
                cpuOverheadMedianMs=np.median(times)*1000,cpuOverheadP95Ms=np.quantile(times,.95)*1000,
                diagnosticQualified=bool(counts["regained"]>=25 and counts["regained"]>counts["lost"] and interval[0]>0),
                forensicWarning="A sampled miss cannot establish that an underlying board was discarded. A recovered king square need not be the entire true board.",
                games=[{k:v for k,v in r.items() if k!="seconds"} for r in games])
    save(ROOT/"results/private-king-census-rc1-audit.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="games"},indent=2))


if __name__=="__main__":
    with compute_slot("audit fogitos private king census games"):
        main()
