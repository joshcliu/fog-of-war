"""Audit the posterior independently and compare a uniform-legal-reply ablation."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import fmean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.reply_frequency.propensity import MoveFeatures

BASE=ROOT/"results/local-reply-propensity-2026-11-14-v1"


def weights(model, previous, row, views):
    keys=[position_key(FowBoard(fen)) for fen,_ in row["belief"]]
    learned=defaultdict(float)
    uniform=defaultdict(float)
    for fen in previous["roots"]:
        b=FowBoard(fen)
        side=b.turn
        assert observation(b, side)==views[0]
        menu={m.uci():m for m in fow_moves(b)}
        if previous["move"] not in menu:
            continue
        b.push(menu[previous["move"]])
        if b.is_attacked_by(b.turn,b.king(side)) or observation(b,side)!=views[1]:
            continue
        opponent_view=observation(b,not side)
        features=MoveFeatures(not side,row["ply"]-1,opponent_view)
        menu=fow_moves(b)
        raw=[]
        for move in menu:
            rate=1.
            for k in features.keys(move):
                seen,expected=model.get(k,(0,0))
                rate=(seen+8*rate)/(expected+8)
            raw.append(rate+2./len(menu))
        total=math.fsum(raw)
        for m,rate in zip(menu,raw,strict=True):
            b.push(m)
            if (not b.is_attacked_by(side,b.king(not side)) and observation(b,side)==views[2]
                    and (world:=position_key(b)) in keys):
                learned[world]+=rate/total
                uniform[world]+=1./len(menu)
            b.pop()
    assert set(keys)==learned.keys()==uniform.keys()
    def normalize(mass):
        s=math.fsum(mass.values())
        return [.25/len(keys)+.75*mass[k]/s for k in keys]
    return keys,normalize(learned),normalize(uniform)


def review():
    summary=read(BASE/"result.json")
    for path,expected in summary["sha256"].items():
        assert sha(ROOT/path)==expected
    logs=read(BASE/"private-choices.json")
    model=read(BASE/"model.json")
    paths=read(BASE/"input-pins.json")
    previous_hashes=read(ROOT/"results/local-reply-frequency-2026-11-14-v1/inputs.json")
    assert {Path(folder).parent.name for folder in paths}.isdisjoint(Path(folder).parent.name for folder in previous_hashes)
    dev=read(BASE/"development.json")["history"]
    grouped=defaultdict(list)
    tally=Counter()
    max_err=0.
    for path,pins in paths.items():
        folder=ROOT/path
        assert all(sha(folder/f)==v for f,v in pins.items())
        game=folder.parent.name
        if not logs[game]:
            continue
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        frames=read(folder/"replay.json")["frames"]
        for record in logs[game]:
            t=record["ply"]
            side=record["side"]
            keys,w,u=weights(model,rows[t-2],record,[f[side] for f in frames[t-2:t+1]])
            err=max(abs(v-recorded[1]) for v,recorded in zip(w,record["belief"],strict=True))
            assert err<1e-9
            max_err=max(max_err,err)
            true=FowBoard()
            for f in frames[1:t+1]:
                true.push_uci(f["move"])
            tally["checked"]+=1
            if record["history"]==dev:
                tally["excludedDevelopment"]+=1
                continue
            if position_key(true) not in keys:
                tally["absent"]+=1
                continue
            i=keys.index(position_key(true))
            grouped[record["history"]].append((math.log(w[i]*len(w)),math.log(w[i]/u[i]),t))
    stats={}
    for phase,test in [("all",lambda t:True),("throughPly12",lambda t:t<=12),("later",lambda t:t>12)]:
        group=[rows for rows in grouped.values() if test(rows[0][2])]
        if group:
            stats[phase]=dict(histories=len(group),weightedVsFlat=fmean(fmean(r[0] for r in g) for g in group),
                  weightedVsUniformLegalReply=fmean(fmean(r[1] for r in g) for g in group))
    assert abs(stats["all"]["weightedVsFlat"]-summary["calibration"]["meanGainByHistory"])<1e-9
    save(BASE/"independent-review.json",dict(checked=tally,maxWeightError=max_err,stats=stats,
         note="Positive numbers are lower log loss at the actual endpoint. Repeated private histories count once. All validation source game IDs differ from the first protocol."))
    print(stats,flush=True)


if __name__=="__main__":
    with compute_slot("audit each probability against an independent private reply enumeration"):
        review()
