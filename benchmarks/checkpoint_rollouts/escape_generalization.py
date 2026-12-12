"""Apply a privately executable second-move plan on unseen sampled worlds."""
from collections import defaultdict
from pathlib import Path
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.escape_policy import group_score, responses
from benchmarks.compute_slot import compute_slot
from benchmarks.private_reply_value.probe import capture_choice
from benchmarks.submission_composition.study import read,save,sha


def fit(rows):
    groups=defaultdict(list)
    for key,scores in rows:
        if key is not None:
            groups[key].append(scores)
    plan={}
    for key,vecs in groups.items():
        scores=list(map(sum,zip(*vecs,strict=True)))
        plan[key]=key[2][scores.index(max(scores))]
    return plan


def apply(rows,plan):
    total=0.
    matches=0
    active=0
    for key,scores in rows:
        if key is None:
            total+=scores
        else:
            active+=1
            if key in plan:
                matches+=1
                action=plan[key]
            else:
                action=capture_choice(key[1],key[2])
            total+=scores[key[2].index(action)]
    return total/len(rows),matches,active


def main():
    design=read(ROOT/"benchmarks/plans/king-escape-generalization-rc1.json")
    base=read(ROOT/design["source"])
    choices=read(ROOT/"results/local-king-escape-2026-11-14-rc1/choices.json")
    origins=read(ROOT/"results/local-survival-archive-expansion-2026-11-14-v1/parents.json")
    evidence=[]
    for c in choices:
        note=c["note"]
        if not (note and note["recommended"]):
            continue
        idx=c["parent"]
        source=origins[idx]
        case=base["cases"][str(idx)]
        name="sketch5-recovery-confirmation-2026-11-13-v1" if source["opponent"]=="streaming-recovery" else "sketch5-private-openings-2026-11-14-v1"
        folder=ROOT/"results"/name/source["game"]/"game"
        trace,=[p for p in folder.glob("*.jsonl") if sha(p)==source["traceSha"]]
        row,=[r for r in map(json.loads,trace.read_text().splitlines()) if r["ply"]==case["ply"]]
        roots=sorted(set(row["roots"]))
        rng=random.Random(f"{source['seed']}/{row['digest']}/{row['ply']}/escape1")
        trained=rng.sample(roots,min(8,len(roots)))
        held=[r for r in roots if r not in trained]
        view=source["privateHistory"]["observations"][-1]
        side=case["side"]=="white"
        first=FowBoard(trained[0])
        menu={m.uci() for m in fow_moves(first)}
        def simulate(fens,a):
            data=[]
            for fen in fens:
                b=FowBoard(fen)
                if b.turn==side and observation(b,side)==view and {m.uci() for m in fow_moves(b)}==menu:
                    data.extend(responses(b,a,float("inf")))
            return data
        arms=[]
        for i,action in enumerate([note["original"],note["alternative"]]):
            train=simulate(trained,action)
            assert group_score(train)==note["survival"][i]
            test=simulate(held,action)
            if test:
                score,hits,active=apply(test,fit(train))
                arms.append(dict(score=score,refit=group_score(test),seenFollowups=hits,liveFollowups=active,
                                 testWorlds=len(test)//2))
            else:
                arms.append(None)
        evidence.append(dict(parent=idx,training=note["survival"],heldArms=arms))
    report=dict(eligible=len(choices),switched=len(evidence),cases=evidence,sourceSha=sha(Path(__file__)))
    save(ROOT/design["output"],report)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("king escape unseen world policy evaluation"):
        main()
