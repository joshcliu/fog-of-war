"""Group recorded opponent encounters by exact private opening at the router's decision."""
from collections import Counter, defaultdict
from math import log
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.checkpoint_routing.qualify_search import OUT
from benchmarks.checkpoint_routing.study import transcript, freeze
from benchmarks.submission_composition.study import read,sha


def signature(side,opening):
    raw=json.dumps([side,opening["views"],opening["moves"]],separators=(",",":")).encode()
    return hashlib.sha256(raw).hexdigest()


def examine():
    test=defaultdict(list); train=defaultdict(Counter)
    for row in read(OUT/"model.json")["examples"]:
        train[signature(row["side"],row["opening"])][row["op"]]+=1
    for pred in read(OUT/"forecasts.json"):
        folder=ROOT/pred["source"];spec=read(folder/"spec.json")
        opening=transcript(folder,spec["color"])
        if not opening:
            continue
        k=signature(spec["color"],opening)
        test[k].append(dict(game=spec["id"],op=spec["opponent"],side=spec["color"],moves=opening["moves"],
                            route=pred["route"],source=pred["source"]))
    cells={}
    for k,rows in test.items():
        labels=Counter(r["op"] for r in rows)
        assert len({r["route"] for r in rows})==1
        cells[k]=dict(training=dict(train.get(k,{})),test=dict(labels),examples=rows)
    overlap=[k for k,g in cells.items() if g["test"].get("auxiliary") and g["test"].get("frozen")]
    same=sum(len(v) for k,v in test.items() if k in train)
    empirical_upper=sum(max(Counter(r["op"] for r in l).values()) for l in test.values())
    identical_pair_errors=sum(min(cells[k]["test"]["auxiliary"],cells[k]["test"]["frozen"]) for k in overlap)
    record=dict(positions=sum(map(len,test.values())),unique=len(test),seenInTraining=same,
                withMultipleTestLabels=sum(len(test[k]) for k,c in cells.items() if len(c["test"])>1),
                empiricalBestCorrect=empirical_upper,indistinguishableAuxiliaryVsFrozenPairs=identical_pair_errors,
                overlapGroups=len(overlap),sharedExamples=sorted(overlap,key=lambda k:-len(test[k])),
                archive=sha(OUT/"forecasts.json"),groups=cells)
    freeze(OUT/"private-ambiguity.json",record)
    print({k:v for k,v in record.items() if k not in ("groups","sharedExamples")})


if __name__=="__main__":
    with compute_slot("audit identical routing histories across opponents"):
        examine()
