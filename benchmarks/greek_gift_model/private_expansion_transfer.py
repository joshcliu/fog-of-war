"""Test transfer of the old private reply predictor to multiple opening and middle games."""
from collections import defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.kernel import Model
from benchmarks.public_policy.private_stream import Stream

HERE=Path(__file__).resolve().parent
ARCH=ROOT/"data/public-top30-greek-gift-month-2026-11-21-v1"
FIELD=ROOT/"results/sketch5-v7-behavioral-entry-field-2026-11-22-v1/match"
KERNEL=ROOT/"results/local-contextual-history-2026-11-16-v1/context.so"
HEAD=ROOT/"results/local-private-context-opponent-2026-11-16-v1/head.json"
ODDS=ROOT/"results/local-native-persistent-opponent-2026-11-16-v1/odds.json"
PLAN=HERE/"private_expansion_protocol.json"
SIDES=("white","black")


def roster():
    ranked=json.loads((ARCH/"snapshot.json").read_bytes())["ranked"]
    peers={r["name"] for r in ranked[1:8]}
    files={g["id"]:g for g in json.loads((ARCH/"manifest.json").read_bytes())["games"]}
    buckets=defaultdict(list)
    for g in json.loads((ARCH/"selection.json").read_bytes()):
        side="white" if g["white"]=="Greek Gift" else "black"
        other=SIDES[1-SIDES.index(side)]
        if g[side+"Version"]==30:
            buckets["Greek Gift","Greek Gift",side].append(g["id"])
        elif g[side+"Version"] in (25,27,28,29) and g[other] in peers:
            buckets["peers",g[other],other].append(g["id"])
    for (panel,team,side),gids in sorted(buckets.items()):
        gids.sort(key=lambda k:sha256(("private-expansion-transfer-v1/"+k).encode()).digest())
        for gid in gids[:24 if panel=="Greek Gift" else 4]:
            f=files[gid]
            yield panel,team,side,gid,ROOT/f["path"],f["sha256"]
    for s in sorted(FIELD.glob("*-off/spec.json")):
        spec=json.loads(s.read_bytes())
        other=SIDES[1-SIDES.index(spec["color"])]
        yield spec["opponent"],spec["opponent"],other,s.parent.name,s.parent/"replay.json.gz",None


def hit(moves, probabilities, action):
    ranked=sorted(range(len(moves)),key=lambda i:(-probabilities[i],moves[i]))
    return int(action in [moves[i] for i in ranked[:4]])


def score(frames, side, model, odds):
    stream=Stream(side)
    rows=[]
    for ply,frame in enumerate(frames[:min(len(frames)-1,48)]):
        view=frame[side]
        features=stream.observe(view,180.)
        if features is None:continue
        moves=features["legal"]
        action=frames[ply+1]["move"]
        turn=ply//2+1
        if turn>=5 and len(moves)>=5:
            keys=[(ord(m[0])-97+8*(int(m[1])-1))+64*(ord(m[2])-97+8*(int(m[3])-1)) for m in moves]
            learned=model.probabilities(view,side=="white",keys)
            flip=0 if side=="white" else 56
            un=[odds[(k&63)^flip | (((k>>6)^flip)<<6)] for k in keys]
            total=sum(un)
            endpoint=[.95*v/total+.05/len(moves) for v in un]
            captures=[i for i,m in enumerate(moves) if view[keys[i]>>6].isalpha() or
                      (view[keys[i]&63].lower()=="p" and m[0]!=m[2])]
            cmass=sum(endpoint[i] for i in captures)
            capture=[(.5*p + (.5*p/cmass if i in captures else 0.)) if captures else p
                     for i,p in enumerate(endpoint)]
            j=moves.index(action)
            assert abs(sum(learned)-1)<1e-8
            rows.append(dict(turn=turn,context=hit(moves,learned,action),endpoint=hit(moves,endpoint,action),
                             capture=hit(moves,capture,action),logGain=math.log(learned[j]/endpoint[j])))
        stream.record(action)
    return rows


def summary(games,lo,hi):
    teams=defaultdict(list)
    for game in games:
        rs=[r for r in game["decisions"] if lo<=r["turn"]<=hi]
        if rs:
            teams[game["team"]].append({k:mean(r[k] for r in rs) for k in ("context","endpoint","capture","logGain")})
    return {k:mean(mean(g[k] for g in gs) for gs in teams.values()) for k in ("context","endpoint","capture","logGain")} | dict(eligibleGames=sum(map(len,teams.values())),teams=len(teams))


def run():
    p=json.loads(PLAN.read_bytes())
    out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    samples=list(roster())
    model=Model.load(KERNEL,ODDS,HEAD)
    tables=json.loads(ODDS.read_bytes())
    assert len(tables)==4096 and all(v>0 for v in tables)
    groups=defaultdict(list)
    for panel,team,side,gid,path,pin in samples:
        raw=path.read_bytes()
        if pin:assert sha256(raw).hexdigest()==pin
        game=json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)
        assert game["id"]==gid
        decisions=score(game["frames"],side,model,tables)
        groups[panel].append(dict(team=team,side=side,id=gid,sha256=sha256(raw).hexdigest(),decisions=decisions))
    record={k:dict(assigned=len(v),all=summary(v,5,24),early=summary(v,5,10),middle=summary(v,11,24)) for k,v in groups.items()}
    panels=[v["all"] for v in record.values()]
    gains=[x["context"]-x["capture"] for x in panels]
    passed=len(panels)==5 and all(x["eligibleGames"]>=20 and x["logGain"]>0 and x["context"]-x["endpoint"]>=.05 for x in panels) and min(gains)>=-.02 and mean(gains)>=.02
    (out/"games.json").write_text(json.dumps(groups))
    result=dict(panels=record,passed=passed,meanCaptureGain=mean(gains),minimumCaptureGain=min(gains),
         hashes={str(f.relative_to(ROOT)):sha256(f.read_bytes()).hexdigest() for f in (HEAD,ODDS,KERNEL,PLAN,Path(__file__))})
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["panels"]))


if __name__=="__main__":
    with compute_slot("v7-private-expansion-transfer"):run()
