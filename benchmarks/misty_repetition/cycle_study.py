"""Compare a private repetition forecast to all relevant referee-adjudicated actions."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.conversion_data import digest, opening
from benchmarks.leaf_learning.conversion_fit import interval
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, outcome, position_key
from research.private_draw_forecast import DrawHistory, probability, recommend

DESIGN = Path(__file__).with_name("cycle_forecast.json")


def roster(p):
    old = read(ROOT/p["reserved"])
    linux = [r for r in old if r["split"]=="linux"]
    reserved_id = {r["id"] for r in old if r["split"]!="linux"}
    reserved_opening = {r["opening"] for r in linux}
    manifest = read(ROOT/p["manifest"])
    assert manifest["bothTop20"] and len(linux)==96
    public = []
    for r in sorted(manifest["games"], key=lambda r:digest(p["id"]+r["id"])):
        if r["id"] in reserved_id:
            continue
        path = ROOT/r["path"]
        assert sha(path)==r["sha256"]
        op = opening(read(path))
        if op in reserved_opening:
            continue
        split = "train" if int(digest(p["id"]+"family"+op)[:12],16)%100<70 else "test"
        public.append(dict(path=r["path"],sha256=r["sha256"],opening=op,id=r["id"],split=split))
        if len(public)==p["publicGames"]:
            break
    assert len(public)==p["publicGames"]
    specs = public+linux
    fixtures = {s["sha256"] for s in sorted(specs,key=lambda x:digest(p["id"]+"exhaust"+x["id"]))[:12]}
    for s in specs:
        s["exhaustive"] = s["sha256"] in fixtures
    sets=[{s["opening"] for s in specs if s["split"]==group} for group in ("train","test","linux")]
    assert not any(a & b for i,a in enumerate(sets) for b in sets[i+1:])
    return specs


def counterfactual(board, move, reps):
    board.push(move)
    try:
        key = position_key(board)
        if reps[key]<2:
            return False
        opponent = board.king(not board.turn)
        return opponent is not None and not board.is_attacked_by(board.turn,opponent)
    finally:
        board.pop()


def process(spec, *, stage, model=None):
    path=ROOT/spec["path"]
    assert sha(path)==spec["sha256"]
    game=read(path)
    frames=game["frames"]
    assert opening(game)==spec["opening"]
    board=FowBoard()
    reps=Counter({position_key(board):1})
    trackers={c:DrawHistory(c) for c in (False,True)}
    raw,proposals,played_draws,candidate_turns,exhaustive_actions=[],[],0,0,0
    trace={}
    v5_side=None
    if stage=="seal" and spec["split"]=="linux":
        for c, side in ((True,"white"),(False,"black")):
            if game[side].startswith("Fogitos v5"):
                v5_side=c
                log=path.with_name("opponent.jsonl")
                summary=read(path.with_name("summary.json"))
                assert summary["opponent"]=="frozen" and (summary["color"]=="black")==c
                trace={r["ply"]:r for r in map(json.loads,log.open())}
                assert len(trace)==sum(i%2==int(not c) for i in range(len(frames)-1))
    for i,(f,nxt) in enumerate(zip(frames,frames[1:])):
        white=board.turn
        side="white" if white else "black"
        other="black" if white else "white"
        action=nxt["move"]
        old_view=frames[i-1][other] if i else None
        trackers[not white].remember(i,f[other],old_view,f["move"])
        menu=fow_moves(board)
        options=trackers[white].alternatives(i,f[side],menu)
        if options:
            candidate_turns+=1
        if stage=="seal" and v5_side==white:
            row=trace[i]
            assert row["move"]==action
            chosen=recommend(model,options,row,{m.uci() for m in menu})
            if chosen!=action:
                guard=row["kingGuard"]
                moves=[action,chosen]
                proposals.append(dict(ply=i,side=side,moves=moves,q=[guard["values"][m] for m in moves],
                    p=[probability(model,options.get(m)) for m in moves],size=row["currentWorlds"]))
        if stage!="seal":
            labels={u:counterfactual(board,board.parse_uci(u),reps) for u in options}
            if spec["exhaustive"]:
                # Independent slow fixture, using the full referee terminal ordering.
                truth=set()
                for m in menu:
                    board.push(m)
                    key=position_key(board);reps[key]+=1
                    if outcome(board,reps)==("1/2-1/2","Threefold repetition"):
                        truth.add(m.uci())
                    reps[key]-=1;board.pop()
                assert truth=={u for u,y in labels.items() if y}
                exhaustive_actions+=len(menu)
            raw.extend([i,u,list(features),int(labels[u])] for u,features in options.items())
            if i==len(frames)-2 and game["reason"]=="Threefold repetition":
                assert labels.get(action) and options[action][1]>=2
                played_draws+=1
        board.push(board.parse_uci(action))
        reps[position_key(board)]+=1
    # The entire independent source cohort has already passed observation/referee validation.
    if stage!="seal":
        assert outcome(board,reps)==(game["result"],game["reason"])
    return dict(id=spec["id"],split=spec["split"],actions=raw,proposals=proposals,
                candidates=candidate_turns,turns=len(frames)-1,playedDraws=played_draws,exhaustive=exhaustive_actions)


def train(rows):
    base=defaultdict(list); detail=defaultdict(list)
    for g in rows:
        for _,_,f,y in g["actions"]:
            base[str(f[0])].append(y)
            detail[",".join(map(str,f))].append(y)
    all_y=[v for ys in base.values() for v in ys]
    mean=sum(all_y)/len(all_y)
    smooth={k:(sum(ys)+8*mean)/(len(ys)+8) for k,ys in base.items()}
    full={k:(sum(ys)+8*smooth[k.split(",")[0]])/(len(ys)+8) for k,ys in detail.items()}
    return dict(overall=mean,base=smooth,detail=full)


def grades(rows,specs,model,seed):
    data=[];full=[];base=[];positive=0;rows_used=0
    for row in rows:
        acts=row["actions"]
        if not acts:
            continue
        data.append(specs[row["id"]])
        full.append(sum((probability(model,f)-y)**2 for _,_,f,y in acts)/len(acts))
        base.append(sum((probability(model,f,full=False)-y)**2 for _,_,f,y in acts)/len(acts))
        positive+=sum(y for _,_,_,y in acts);rows_used+=len(acts)
    return dict(games=len(rows),gamesWithOptions=len(data),optionLabels=rows_used,drawOptions=positive,
                fullBrier=sum(full)/len(data),baseBrier=sum(base)/len(data),
                difference=interval(data,[a-b for a,b in zip(full,base)],seed))


def main():
    p=read(DESIGN);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    try:
        specs=roster(p); keyed={s["id"]:s for s in specs};assert len(keyed)==len(specs)
        save(out/"roster.json",specs)
        source=[DESIGN,Path(__file__),ROOT/"research/private_draw_forecast.py",ROOT/"vendor/mit-starter/referee.py",
                ROOT/"benchmarks/leaf_learning/conversion_fit.py",ROOT/p["manifest"],ROOT/p["reserved"]]
        logs=[(ROOT/s["path"]).with_name("opponent.jsonl") for s in specs if s["split"]=="linux" and
              "Fogitos v5" in str(read((ROOT/s["path"]))["black"])+str(read((ROOT/s["path"]))["white"])]
        save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in source+logs})
        fit=[s for s in specs if s["split"]=="train"];test=[s for s in specs if s["split"]!="train"]
        with ProcessPoolExecutor(p["compute"]["localWorkers"]) as pool:
            train_rows=list(pool.map(partial(process,stage="train"),fit,chunksize=3))
            model=train(train_rows);save(out/"model.json",model)
            print("Fitted on",len(fit),"games",flush=True)
            choices=list(pool.map(partial(process,stage="seal",model=model),[s for s in test if s["split"]=="linux"],chunksize=3))
            save(out/"decisions.json",choices)
            tests=list(pool.map(partial(process,stage="grade"),test,chunksize=3))
        rows=train_rows+tests
        assert not any(y and f[1]<2 for g in rows for _,_,f,y in g["actions"])
        save(out/"labels.json",rows)
        scores={s:grades([g for g in tests if g["split"]==s],keyed,model,p["seed"]) for s in ("test","linux")}
        labels={g["id"]:{(i,m):y for i,m,_,y in g["actions"]} for g in tests}
        first=[];total_changes=0
        for g in choices:
            total_changes+=len(g["proposals"])
            if not g["proposals"]:
                continue
            s=keyed[g["id"]];r=g["proposals"][0]
            factual=[labels[g["id"]].get((r["ply"],m),0) for m in r["moves"]]
            # Positive when it takes a draw in a bad position or avoids one in a good position.
            sign=int(r["q"][0]<0)-int(r["q"][0]>0)
            first.append(dict(id=g["id"],seed=s["seed"],**r,draws=factual,benefit=sign*(factual[1]-factual[0])))
        families=len({r["seed"] for r in first});gain=sum(r["benefit"] for r in first)
        qualified=all(r["difference"]["interval"][1]<0 and r["difference"]["families"]>=8 for r in scores.values())
        result=dict(scores=scores,proposed=total_changes,first=first,firstSeedFamilies=families,netCorrect=gain,
                    auditedAllOptions=sum(g["exhaustive"] for g in rows),actualPlayedDraws=sum(g["playedDraws"] for g in rows),
                    games=len(rows),turns=sum(g["turns"] for g in rows),modelSha=sha(out/"model.json"),
                    selectionSha=sha(out/"decisions.json"),labelsSha=sha(out/"labels.json"),
                    allowedToBranch=qualified and families>=6 and gain>0)
        save(out/"review.json",result);print(json.dumps({k:v for k,v in result.items() if k!="first"}))
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    with compute_slot("private repetition forecasts and choice audit"):
        main()
