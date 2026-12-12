#!/usr/bin/env python3
"""Where the true board stands among the search roots, by ply, for arms run with the truth file.

  python root_share.py RUN ARM[,ARM...]

Per band of the game's ply: searches; share with the what-if lift acting; the true board among the search roots;
its share of the root prior (median when among the roots, mean over all searches); the number of boards the search
ran on (median of "positions": the belief after our own observation, far below the update's peak); how often the
true board is the heaviest board; its mean weight; and the mean sum of squared weights, which is what a calibrated
belief would give the true board on average.
"""
import json, glob, statistics, collections, sys
run, arms = sys.argv[1], sys.argv[2].split(',')
BANDS = ((1, 20), (21, 40), (41, 50), (51, 60), (61, 80), (81, 100), (101, 140), (141, 999))
for arm in arms:
    d = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in glob.glob(f"{run}/metrics/{arm}-*.candidate.jsonl"):
        white = "-white" in f
        for l in open(f):
            if not l.strip():
                continue
            m = json.loads(l); m = m.get("metrics", m)
            if m.get("decisionSource") != "search" or "truthInBelief" not in m:
                continue
            ply = 2 * m["seq"] - (1 if white else 0); b = next(x for x in BANDS if x[0] <= ply <= x[1])
            v = d[b]
            v["sampled"].append(bool(m.get("truthSampled")))
            v["lifted"].append(bool(m.get("truthLifted")))
            if m.get("truthPrior", -1) >= 0:
                v["prior"].append(m["truthPrior"])
            v["priorall"].append(max(0., m.get("truthPrior", -1)))
            if m.get("positions"):
                v["n"].append(m["positions"])
            if "truthBeliefLift" in m and m.get("positions") and m.get("beliefEffective"):
                # truthBeliefLift is the true board's weight times the number of boards searched on ("positions").
                # A calibrated belief gives the true board, on average, the sum of its squared weights.
                v["w"].append(max(0., m["truthBeliefLift"]) / m["positions"]); v["sq"].append(1. / m["beliefEffective"])
                v["top"].append(m.get("truthBeliefRank", -1) == 0)
    print(f"{arm}, our side: the true board among the search roots, its share of the root prior, and the belief's calibration")
    print("  ply      searches  lifted  among roots  root share median (when among)  mean over all   boards median   true board heaviest   its mean weight   mean sum of squared weights")
    for b in BANDS:
        v = d[b]
        if not v["sampled"]:
            continue
        print(f"  {b[0]:3d}-{b[1]:<4d} {len(v['sampled']):7d}  {100*sum(v['lifted'])/len(v['lifted']):5.1f}%     {100*sum(v['sampled'])/len(v['sampled']):5.1f}%          "
              f"{100*statistics.median(v['prior']) if v['prior'] else 0:5.1f}%                  {100*statistics.mean(v['priorall']):5.1f}%            "
              f"{statistics.median(v['n']) if v['n'] else 0:7.0f}           {100*sum(v['top'])/max(1,len(v['top'])):5.1f}%           "
              f"{statistics.mean(v['w']) if v['w'] else 0:.4f}            {statistics.mean(v['sq']) if v['sq'] else 0:.4f}")
