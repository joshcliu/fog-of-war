"""Combine source indexes into one training manifest keyed by complete move trajectory."""
from collections import defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
from statistics import median
import sys


def records(path):
    with gzip.open(path, "rt") as handle:
        for line in handle:
            yield json.loads(line)


def summarize(folder):
    origins = defaultdict(set)
    types = defaultdict(set)
    sources = defaultdict(set)
    traces = defaultdict(set)
    prefixes = {}
    outcomes = defaultdict(set)
    canonical = {}
    best = {}
    manifests = {}
    suffices = defaultdict(set)
    tensor = set()
    embedded = set()
    sidecars = set()
    views = set()
    clocks = set()
    reasons = {}
    studies_v7 = set()
    ply = {}
    opening_seqs = defaultdict(set)
    @lru_cache(maxsize=None)
    def available(path):
        return (folder.parent/path).is_file() or (folder/"recovered"/path).is_file()

    for host in ("local", "sketch5"):
        for suffix in ("","-extra"):
            manifest = host + suffix
            for row in records(folder/(manifest+".jsonl.gz")):
                kind = row["type"]
                if kind == "summary":
                    manifests[manifest] = row
                    continue
                if kind == "error":continue
                path = row["path"]
                key = row["key"]
                if kind.startswith("continuation"):
                    suffices[(host,kind)].add(path)
                    continue
                origins[key].add(host)
                types[key].add(kind)
                sources[kind].add(key)
                outcomes[key].add(row["result"])
                ply[key] = row["plies"]
                prefixes[key] = row["opening8"]
                if row["opening8"]:opening_seqs[kind].add(row["opening8"])
                study = path.split("/",1)[0]
                traces[kind].add(study)
                if kind=="frames" and study.startswith("sketch5-v7-"):
                    studies_v7.add(key)
                if row.get("tensor"):
                    tensor.add(key)
                if row.get("embedded"):embedded.add(key)
                if row.get("sidecars"):sidecars.add(key)
                if row.get("truth") and row.get("views"):views.add(key)
                if row.get("clocks"):clocks.add(key)
                rank = (available(path),kind=="frames",row.get("embedded",False) or row.get("sidecars",False),row.get("tensor",False),
                        host=="local")
                if key not in best or rank>best[key]:
                    canonical[key] = {"source":path,"gameIndex":row.get("index"),"seed":row.get("seed"),
                                      "sourceKind":kind,"white":row.get("white"),"black":row.get("black"),
                                      "reason":row.get("reason")}
                    best[key]=rank
                    reasons[key]=row.get("reason")
    if len(manifests)!=4:raise ValueError("At least one source inventory is incomplete")
    cohorts = {k:dict(trajectories=len(v),plies=sum(ply[x] for x in v),studies=len(traces[k]),
                       openingsOfEightPlies=len(opening_seqs[k])) for k,v in sources.items()}
    unlocatable=set()
    with gzip.open(folder/"games.jsonl.gz","wt",compresslevel=4) as output:
        for key,c in sorted(canonical.items()):
            path=c["source"]
            if not (folder.parent/path).is_file():
                alt=folder/"recovered"/path
                if alt.is_file():
                    path=str(alt.relative_to(folder.parent))
                else:
                    unlocatable.add(key)
                    path=None
            json.dump(dict(**c, key=key, localFile=path, plies=ply[key], opening8=prefixes[key],
                           results=sorted(outcomes[key]), kinds=sorted(types[key]), archivedOn=sorted(origins[key])),
                      output,separators=(",",":"))
            output.write("\n")
    result = dict(fullStartTrajectories=len(ply),plies=sum(ply.values()),cohorts=cohorts,
                  fullStartTrajectoriesOnBoth=len([v for v in origins.values() if len(v)==2]),
                  onlyOnServerAtCensus=sum(v=={"sketch5"} for v in origins.values()),
                  onlyLocalAtCensus=sum(v=={"local"} for v in origins.values()),
                  canonicalRowsWithNoLocalData=len(unlocatable),
                  distinctEightPlyOpeningPrefixes=len(set(prefixes.values())-{None}),
                  finishedBeforePlyEight=sum(x<8 for x in ply.values()),
                  multiOutcomeSequences=sum(len(v)>1 for v in outcomes.values()),
                  completePrivateViewsAndTruth=len(views),pliesWithBothViewsAndTruth=sum(ply[x] for x in views),
                  clocks=len(clocks),sameFolderTelemetryFiles=len(sidecars),embeddedSearchTelemetry=len(embedded),
                  savedTensors=len(tensor),v7NamedStudiesFrameTrajectories=len(studies_v7),
                  v7NamedStudiesFramePlies=sum(ply[x] for x in studies_v7),
                  conditionalSuffixFiles=len(set.union(*suffices.values())) if suffices else 0,
                  sourceInventories=manifests,sharedByFormat={k:sum(len(types[x])>1 for x in v) for k,v in sources.items()},
                  medianFrameReplayPlies=median(ply[x] for x in sources["frames"]),
                  medianRlGamePlies=median(ply[x] for x in sources["rl"]))
    (folder/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__=="__main__":
    result=summarize(Path(sys.argv[1]))
    print(json.dumps({k:v for k,v in result.items() if k!="sourceInventories"},indent=2))
