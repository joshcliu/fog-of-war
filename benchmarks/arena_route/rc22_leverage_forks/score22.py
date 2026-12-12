"""Grade deduplicated, matched forced continuations within parent games."""
from collections import Counter
import gzip
import json
import random
from support import ARMS, COLORS, FAMILIES, PLAN, REPEATS, arm_moves, proposal_seed, sha256, streams, validate_decision
from comparison import checked_pair

PAIRS=(("targeted","independent"),("targeted","stock"),("independent","stock"))


def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as stream:
        return json.load(stream)


def points(color,result):
    white={"1-0":1.,"0-1":0.,"1/2-1/2":.5}[result]
    return white if color=="white" else 1-white


def clocks(frames):
    for prior,n in zip(frames,frames[1:]):
        side=prior["ply"]%2
        if (n["ply"]!=prior["ply"]+1 or not n["move"] or
            n["clocks"][1-side]!=prior["clocks"][1-side] or not 0<=n["clocks"][side]<=prior["clocks"][side]+2.000001):
            raise ValueError(("Invalid clock ledger",prior["ply"]))


def verify_origin(build,pair,color,gate):
    d=build/f"origin-{pair:02d}-{color}"
    end=read(d/"result.json")
    if ((d/"error.json").exists() or (end["pair"],end["color"],end["stage"])!=(pair,color,"origin")
       or end["seatSeeds"]!=streams(pair,color) or end["build"]!=sha256(build/"build.json")
       or read(build/"build.json")["gate"]!=gate):
        raise ValueError(("Corrupt parent",d))
    prefix=read(d/"prefix.json.gz")
    frames,trace=prefix["frames"],prefix["trace"]
    clocks(frames)
    if frames[0]["clocks"]!=[180.,180.] or len(frames)!=len(trace)+1:
        raise ValueError(("Missing parent frames",d))
    side=COLORS.index(color)
    complete=incomplete=direct=tails=0
    expected=[]
    events=[]
    cost={a:Counter() for a in ARMS}
    first={}
    totals={f"{a}-{b}":Counter() for a,b in PAIRS}
    for path in sorted(d.glob("decision-*.json")):
        seq=int(path.stem.split("-")[1])
        ply=2*(seq-1)+side
        row=trace[ply]
        detail=read(path)
        valid=checked_pair(detail["answers"],row,proposal_seed(pair,color,seq),PLAN["menus"],PLAN["updates"])
        if any(valid[k]!=detail[k] for k in valid) or row["decision"]!=seq or row["move"]!=frames[ply+1]["move"]:
            raise ValueError(("Conflicting decision",path))
        validate_decision(detail,row)
        if detail["incomplete"]:
            incomplete+=1
            continue
        complete+=1
        direct+=int(detail["answers"]["paired"]["directUsed"])
        for arm in ARMS:
            n=detail["answers"][arm]
            cost[arm].update(nodes=n["nodesAfter"]-n["nodesBefore"],evals=n["evaluatorCallsAfter"]-n["evaluatorCallsBefore"],
                             nativeMicros=n["workMicros"],elapsed=detail["workSeconds"][arm])
        moves=arm_moves(detail,row)
        actions=set(moves.values())
        if len(actions)<2:
            continue
        expected.append(seq)
        ev=d/f"event-{seq:04d}"
        origin,result=read(ev/"origin.json"),read(ev/"result.json")
        if (origin["ply"]!=ply or origin["seq"]!=seq or origin["row"]["move"]!=row["move"]
            or origin["moves"]!=moves or result["moves"]!=moves or result["seq"]!=seq
            or origin["commonDebit"]!=max(detail["workSeconds"].values()) or len(result["repeats"])!=REPEATS):
            raise ValueError(("Invalid fork origin",ev))
        expected_bank=origin["postStockClocks"].copy()
        expected_bank[side]+=2.-origin["commonDebit"]
        diffs={k:[] for k in totals}
        for r,rep in enumerate(result["repeats"]):
            seeds=streams(pair,color,seq,r)
            if set(rep["order"])!=actions or len(rep["order"])!=len(actions) or rep["repeat"]!=r or rep["seeds"]!=seeds:
                raise ValueError(("Wrong fork roles or distinct actions",ev,r))
            common=None
            scores={}
            for move in sorted(actions):
                v=read(ev/f"tail-{r}-{move}.json.gz")
                signature=[v[k] for k in ("resume","signatures","startClocks")]
                if (common is not None and signature!=common or v["move"]!=move or v["ending"]!=rep["outcomes"][move]
                    or v["ending"]["failedSide"] is not None or v["frames"][0]["move"]!=move
                    or len(v["frames"])!=len(v["trace"]) or any(abs(x-y)>1e-6 for x,y in zip(v["startClocks"],expected_bank,strict=True))
                    or any([rr["seed"] for rr in rows]!=[seed,seed] for rows,seed in zip(v["resume"],seeds,strict=True))):
                    raise ValueError(("Contaminated forced branch",ev,r,move))
                common=signature
                clocks([frames[ply],*v["frames"]])
                scores[move]=points(color,v["ending"]["result"])
                tails+=1
            for a,b in PAIRS:
                if moves[a]!=moves[b]:
                    key=f"{a}-{b}"
                    diff=scores[moves[a]]-scores[moves[b]]
                    diffs[key].append(diff)
                    totals[key].update({"firstArmPoints":scores[moves[a]],"secondArmPoints":scores[moves[b]],
                                      "win" if diff>0 else "loss" if diff<0 else "tie":1,"repeats":1})
        if len(list(ev.glob("tail-*.json.gz")))!=REPEATS*len(actions):
            raise ValueError(("Unexpected number of tails",ev))
        for key,values in diffs.items():
            if values and key not in first:
                first[key]=sum(values)/REPEATS
        events.append(dict(seq=seq,moves=moves,deltas=diffs))
    stat=end["counts"]
    if (expected!=end["events"] or expected!=sorted(int(e.name.split("-")[1]) for e in d.glob("event-*"))
        or (stat["complete"],stat["incomplete"],stat["direct"])!=(complete,incomplete,direct)
        or stat["opportunities"]!=stat["busy"]+complete+incomplete):
        raise ValueError(("Missing or unexpected decisions",d))
    return dict(pair=pair,color=color,counts=stat,baselinePoints=points(color,end["terminal"][0]),terminal=end["terminal"],events=events,
                forkGames=tails,contrasts={k:first.get(k,0.) for k in totals},totals={k:dict(v) for k,v in totals.items()},
                cost={a:dict(v) for a,v in cost.items()},evidence={str(p.relative_to(d)):sha256(p) for p in sorted(d.rglob("*")) if p.is_file()})


def final(rows):
    keyed={(r["pair"],r["color"]):r for r in rows}
    if len(rows)!=2*FAMILIES or set(keyed)!={(i,c) for i in range(FAMILIES) for c in COLORS}:
        raise ValueError("Incomplete set of 64 matched parents")
    def summarize(sub):
        counts=sum((Counter(r["counts"]) for r in sub),Counter())
        return dict(games=len(sub),counts=dict(counts),baselinePoints=sum(r["baselinePoints"] for r in sub),
                    decisionsForked=sum(len(r["events"]) for r in sub),forkGames=sum(r["forkGames"] for r in sub),
                    allForcedContrasts={k:dict(sum((Counter(r["totals"][k]) for r in sub),Counter())) for k in sub[0]["totals"]})
    out=summarize(rows)
    out["byColor"]={c:summarize([r for r in rows if r["color"]==c]) for c in COLORS}
    out["contrasts"]={}
    for a,b in PAIRS:
        k=f"{a}-{b}"
        families=[sum(keyed[i,c]["contrasts"][k] for c in COLORS)/2 for i in range(FAMILIES)]
        rng=random.Random(222202)
        sample=sorted(sum(rng.choices(families,k=FAMILIES))/FAMILIES for _ in range(20_000))
        out["contrasts"][k]=dict(mean=sum(families)/FAMILIES,interval=[sample[499],sample[19499]],
                    discordantGames=sum(any(e["moves"][a]!=e["moves"][b] for e in r["events"]) for r in rows))
    out["forfeits"]=0
    out["passed"]=out["contrasts"]["targeted-independent"]["interval"][0]>0
    return out
