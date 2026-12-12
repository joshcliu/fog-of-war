import json, glob, statistics, collections, sys, math
run, arm = sys.argv[1], sys.argv[2]
BANDS = ((1, 20), (21, 40), (41, 50), (51, 60), (61, 80), (81, 100), (101, 140), (141, 999))
d = collections.defaultdict(lambda: collections.defaultdict(list))
for f in glob.glob(f"{run}/metrics/{arm}-*.candidate.jsonl"):
    white = "-white" in f
    for l in open(f):
        if not l.strip():
            continue
        m = json.loads(l); m = m.get("metrics", m)
        if m.get("decisionSource") != "search" or "truthInBelief" not in m or not m.get("positions") or m["positions"] < 2:
            continue
        ply = 2 * m["seq"] - (1 if white else 0); b = next(x for x in BANDS if x[0] <= ply <= x[1])
        v = d[b]
        w = max(0., m.get("truthBeliefLift", -1)) / m["positions"] if m.get("truthInBelief") else 0.
        v["w"].append(w)
        v["prior"].append(max(0., m.get("truthPrior", -1)))
        v["all"].append(max(0., m.get("truthPriorAll", -1)))
        v["like"].append(max(0., m.get("truthLikeShare", -1)))
        v["reach"].append(max(0., m.get("truthReachShare", -1)))
        v["groups"].append(m.get("truthGroups", 0)); v["copies"].append(m.get("truthCopies", 0))
        v["roots"].append(m.get("rootWorlds", 0))
mean = statistics.mean
gm = lambda x: math.exp(mean(math.log(max(1e-4, t)) for t in x))
print(f"{arm}: the true board's share under each part of the root prior (mean over all searches; geometric mean floored at 0.0001 in brackets)")
print("  ply      searches  roots med  groups med  copies med   belief weight      root prior (its group)   root prior (all copies)   likelihood part    reach part")
for b in BANDS:
    v = d[b]
    if not v["w"]:
        continue
    cell = lambda k: f"{100*mean(v[k]):5.1f}% ({100*gm(v[k]):5.2f}%)"
    print(f"  {b[0]:3d}-{b[1]:<4d} {len(v['w']):7d}   {statistics.median(v['roots']):6.0f}     {statistics.median(v['groups']):6.0f}       {statistics.median(v['copies']):4.0f}     {cell('w')}      {cell('prior')}          {cell('all')}       {cell('like')}   {cell('reach')}")
