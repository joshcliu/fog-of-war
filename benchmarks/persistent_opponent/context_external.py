"""Score the frozen context model on the defenders' authentic moves in the concurrent match."""
from collections import defaultdict
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent import private_context as ctx
from benchmarks.submission_composition.study import read,save,sha

PANEL="sketch5-native-persistent-opponent-2026-11-16-v2/games"


def review():
    base=ROOT/"results"/PANEL
    protocol=read(base/"protocol.json")
    assert read(base/"gate.json")["completed"] and read(base/"inputs-before.json")==read(base/"inputs-after.json")
    rows=[g for g in protocol["games"] if g["stage"]=="population"]
    assert len(rows)==48
    records=[dict(study=PANEL,id=g["id"],seed=g["seed"],opponent=g["opponent"],
                  replaySha256=sha(base/g["id"]/"game/replay.json")) for g in rows]
    assert all(read(base/g["id"]/"game/audit.json")["passed"] for g in rows)
    spec=read(ctx.PLAN)
    families=read(ROOT/spec["families"])
    assert not {r["seed"] for r in records}&{r["seed"] for r in families["train"]+families["test"]}
    path=ROOT/spec["output"]
    frozen=read(path/"review.json")
    assert frozen["source"]==sha(Path(ctx.__file__)) and frozen["artifact"]==sha(path/"head.json")
    head=read(path/"head.json")
    assert head["baseline"]==sha(ROOT/spec["parent"])
    # This match harness spells candidate color as a word; archived games use a boolean.
    colors={g["id"]:{"white":g["color"]=="white"} for g in rows}
    with patch.object(ctx,"games",lambda name:colors if name==PANEL else None):
        x,k,start,lens,choices,gid=ctx.design(records)
    baseline=np.log(np.array(read(ROOT/spec["parent"]))[k])
    logits=[baseline,baseline+x@np.array(head["weights"])]
    losses=[]
    for raw in logits:
        probs=.95*ctx.distribution(raw,start,lens)+.05/np.repeat(lens,lens)
        np.testing.assert_allclose(np.add.reduceat(probs,start),1)
        losses.append(-np.log(probs[choices]))
    groups=defaultdict(lambda:defaultdict(list))
    for i,rec in enumerate(records):
        include=gid==i
        assert include.any()
        groups[rec["opponent"]][rec["seed"]].append([float(a[include].mean()) for a in losses])
    summary={}
    for opponent,pairs in groups.items():
        assert len(pairs)==12 and all(len(v)==2 for v in pairs.values())
        values=np.stack([np.mean(v,axis=0) for v in pairs.values()])
        rng=np.random.default_rng(219116111)
        delta=values[:,0]-values[:,1]
        interval=np.quantile(delta[rng.integers(12,size=(20000,12))].mean(axis=1),[.025,.975])
        summary[opponent]=dict(endpointThenContext=values.mean(axis=0).tolist(),gainInterval95=interval.tolist())
    target=ROOT/"results/local-opponent-context-external-2026-11-16-v1";target.mkdir(exist_ok=False)
    save(target/"review.json",dict(games=len(records),moves=len(start),byDefender=summary,head=frozen["artifact"],
         qualification="External prediction only; the games ran with the endpoint model, and most game scores were known before fitting the context model."))
    print(summary)


if __name__=="__main__":
    with compute_slot("frozen opponent model predictions on completed population matches"):
        review()
