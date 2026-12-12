"""Train a search-backed challenger from terminal game points, then freeze and compare."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import gzip
from pathlib import Path
import shlex
import shutil
import sys
from types import SimpleNamespace

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation.boundary_probe import digest,replay
from benchmarks.v6_sparring.build_actor import build


def save(path,data):
    with path.open("x") as f:
        json.dump(data,f,indent=2)
        f.write("\n")


def freeze(out,label,weights):
    model=out/(label+".txt")
    if not np.isfinite(weights).all():raise ValueError("Invalid response weights")
    with model.open("x") as f:
        print("fogitos-response-actor-v1",*(format(float(w),".17g") for w in weights),file=f)
    wrapper=out/(label+".sh")
    wrapper.write_text("#!/bin/sh\nexport FOW_RESEARCH_RESPONSE_ACTOR="+shlex.quote(str(model))+
                       "\nexec "+shlex.quote(str(out/"actor"))+' "$@"\n')
    wrapper.chmod(0o700)
    return wrapper


def policy(rows,weights,chosen,native):
    """Independent actor distribution and analytic log-probability gradient."""
    choices=list(rows)
    x=np.array([rows[m] for m in choices],dtype=float)
    if x.shape!=(len(rows),7) or not np.isfinite(x).all():raise ValueError("Invalid private features")
    logits=x[:,0]+4*x[:,1]+x@weights
    exp=np.exp(logits-logits.max())
    soft=exp/exp.sum()
    prob=soft*.5
    prob[choices.index(native)]+=.5
    a=choices.index(chosen)
    gradient=(x[a]-soft@x)*(.5*soft[a]/prob[a])
    return prob[a],gradient


def qualify(plan,out,wrapper):
    matches=0;decision_rows=0
    for i,c in enumerate(plan["fixtures"]):
        data=json.loads((ROOT/c["input"]).read_text())
        private={k:data[k] for k in ("ownMoves","privateWire")}
        args=SimpleNamespace(brain=out/"native",rounds=8,engine=ROOT/plan["engine"],seed=plan["contractSeed"]+i)
        release=replay(args,c["side"],private)
        args.brain=out/"actor"
        disabled=replay(args,c["side"],private)
        for a,b in zip(release,disabled,strict=True):
            for key in ("choice","strategy","positions","expansions","rootWorlds","iterations"):
                assert a[key]==b[key],key
            matches+=1
        args.brain=wrapper
        last=replay(args,c["side"],private)[-1]
        if "sparringFeatures" not in last:continue
        # The frozen trace exports only positive post-purification probabilities.
        # Verify the full candidate menu against the referee after private inference.
        with gzip.open((ROOT/c["input"]).with_name("prefix.json.gz")) as f:
            prefix=json.load(f)
        board=live.referee.FowBoard()
        for row in prefix["trace"]:board.push(board.parse_uci(row["move"]))
        legal={m.uci() for m in live.referee.fow_moves(board)}
        assert release[-1]["choice"]==last["sparringNative"] and last["choice"] in last["sparringFeatures"]
        assert set(last["sparringFeatures"])<=legal
        prob,grad=policy(last["sparringFeatures"],np.zeros(7),last["choice"],last["sparringNative"])
        assert abs(prob-last["sparringProbability"])<1e-8
        assert np.allclose(last["sparringGradient"],grad,atol=1e-8)
        decision_rows+=1
    if decision_rows<2:raise ValueError("Insufficient release fixture activation")
    return dict(defaultOffTurns=matches,policyAndGradientRows=decision_rows)


def play(plan,out,s,wrapper,weights):
    dest=out/s["id"];dest.mkdir()
    game=live.Game()
    focal=s["side"]
    with ExitStack() as scope:
        seats=[]
        for i in (0,1):
            brain=wrapper if i==focal else out/"native"
            args=SimpleNamespace(brain=brain,role="candidate",seed=s["seed"]+1000000*i,engine=ROOT/plan["engine"],
                                 rounds=plan["rounds"],laboratory=False,metrics=None)
            seat=live.Seat(live.CONTROL,args,("w","b")[i]);scope.callback(seat.close);seats.append(seat)
        outcome=live.play(game,seats)
    if not outcome:raise RuntimeError("Missing terminal outcome")
    live.log_game(dest,"game",game,outcome)
    audit_frames(dict(frames=game.frames,**outcome),800)
    log_gradient=np.zeros(7)
    activated=changed=0
    board=live.referee.FowBoard()
    for ply,row in enumerate(game.trace):
        legal={m.uci() for m in live.referee.fow_moves(board)}
        board.push(board.parse_uci(row["move"]))
        if ply%2!=focal:continue
        if "sparringGradient" not in row:continue
        native=row["sparringNative"];chosen=row["move"]
        assert chosen in row["sparringFeatures"] and native in row["sparringFeatures"] and set(row["sparringFeatures"])<=legal
        p,g=policy(row["sparringFeatures"],weights,chosen,native)
        assert abs(p-row["sparringProbability"])<1e-8 and np.allclose(g,row["sparringGradient"],atol=1e-8)
        log_gradient+=g;activated+=1;changed+=int(native!=chosen)
    result=dict(**s,points=points(outcome,focal),outcome=outcome,plies=len(game.trace),
                eligible=activated,switched=changed,gradient=log_gradient.tolist(),finalClocks=game.clocks)
    save(dest/"result.json",result)
    print(s["id"],result["points"],result["plies"],activated,changed,outcome["reason"],flush=True)
    return result


def study(path,plan):
    for name,pin in plan["pins"].items():
        if digest(ROOT/name)!=pin:raise ValueError("Changed input "+name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(ROOT/plan["base"],out)
        w=np.zeros(7);initial=freeze(out,"initial",w);actor=initial
        save(out/"contract.json",qualify(plan,out,initial))
        save(out/"artifacts.json",dict(native=digest(out/"native"),actor=digest(out/"actor")))
        all_games=[]
        with ThreadPoolExecutor(max_workers=plan["workers"]) as pool:
            for batch in range(2):
                steps=[s for s in plan["training"] if s["batch"]==batch]
                runs=list(pool.map(lambda s:play(plan,out,s,actor,w),steps))
                all_games.extend(runs)
                # Sum score-function gradients through each trajectory, then
                # average games. A draw has zero advantage against the 0.5 baseline.
                update=np.mean([(r["points"]-.5)*np.array(r["gradient"]) for r in runs],axis=0)
                w=w+.5*update/max(1.,np.linalg.norm(update)/2.)
                actor=freeze(out,"trained-"+str(batch+1),w)
                save(out/f"update-{batch+1}.json",dict(games=[r["id"] for r in runs],gradient=update.tolist(),
                     weights=w.tolist(),modelSha256=digest(out/f"trained-{batch+1}.txt")))
            arms={"native":(out/"native",np.zeros(7)),"initial":(initial,np.zeros(7)),"trained":(actor,w)}
            runs=list(pool.map(lambda s:play(plan,out,s,*arms[s["arm"]]),plan["validation"]))
        def totals(rows):
            return dict(games=len(rows),points=sum(r["points"] for r in rows),
                        forfeits=sum(bool(r["outcome"]["failedSide"]) for r in rows),
                        switches=sum(r["switched"] for r in rows),eligible=sum(r["eligible"] for r in rows))
        evaluated={arm:totals([r for r in runs if r["arm"]==arm]) for arm in arms}
        summary=dict(training=totals(all_games),validation=evaluated,validatedModel=digest(out/"trained-2.txt"),
                     qualification=bool(totals(all_games)["forfeits"]==0 and all(not r["outcome"]["failedSide"] for r in runs)
                      and np.linalg.norm(w)>1e-6 and evaluated["initial"]["switches"]>0 and evaluated["trained"]["switches"]>0),
                     scope="fixed-work engineering and training feasibility, no promotion")
        save(out/"summary.json",summary);print(json.dumps(summary),flush=True)
    except BaseException as e:
        save(out/"failure.json",dict(error=repr(e)))
        raise


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    with compute_slot("v6 search-backed response actor"):
        study(path,json.loads(path.read_text()))
