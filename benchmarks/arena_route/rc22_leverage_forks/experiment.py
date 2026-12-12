"""Play an ordinary private stock/v10 parent and every requested same-state counterfactual."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import random
import runpy
from types import SimpleNamespace

from support import ARMS,COLORS,PLAN,REPEATS,HERE,arm_moves,cow,make_seat,proposal_seed,runtime,sha256,streams,validate_decision

BUILD=HERE/"lab-build"
AUDIT=HERE.parent/PLAN["stockAudit"]
SERIAL={"FOW_BELIEF_THREADS":"1","FOW_ENGINE_SECONDS":"30","FOW_WORKERS":"1"}


def tails(fork,game,seats,row,moves,debit,pair,color,dest,fixture=False):
    """Compute every distinct action once per seed; keep a separate identity twin in qualification."""
    by_action=dict.fromkeys(moves.values())
    receipts=[]
    for r in range(REPEATS):
        seeds=streams(pair,color,row["decision"],r,fixture)
        labels=list(moves) if fixture else list(by_action)
        random.Random(seeds[0]).shuffle(labels)
        paths={}
        for key in labels:
            move=moves[key] if fixture else key
            result=cow.play_tail(fork,game,seats,row,move,seeds,debit,2 if fixture else None)
            cow.gzip_save(dest/f"tail-{r}-{key}.json.gz",result)
            paths[key]=result
        first=paths[labels[0]]
        for branch in paths.values():
            if any(branch[k]!=first[k] for k in ("signatures","resume","startClocks")):
                raise ValueError("Different COW origin, role seeds or bank across forced moves")
            if branch["ending"]["failedSide"] is not None:
                raise ValueError(("Forfeit in paired continuations",branch["ending"]))
            if fixture:
                keys=("move","positions","rootWorlds","beliefEffective","expansions","iterations","strategy")
                if len(branch["trace"])!=3 or any(any(x.get(k)!=y.get(k) for k in keys)
                        for x,y in zip(branch["trace"],first["trace"],strict=True)):
                    raise ValueError("Fixed-work identity twins diverged")
        receipts.append(dict(repeat=r,order=labels,seeds=seeds,
            outcomes={k:v["ending"] for k,v in paths.items()},
            seedPreview=[g[0]["preview"] for g in first["resume"]]))
    if len({tuple(m["seedPreview"]) for m in receipts})!=REPEATS:
        raise ValueError("Reused native RNG streams across repeats")
    return receipts


def run(args):
    color,pair=args.color,args.pair
    fixture=args.stage=="qualify"
    live=args.stage=="qualify-work"
    if (fixture or live) and pair!=0:
        raise ValueError("Wrong qualification slot")
    gate=cow.admission(AUDIT)
    manifest=json.loads((BUILD/"build.json").read_text())
    fingerprint=sha256(BUILD/"build.json")
    if gate!=PLAN["auditDecisionSHA256"] or manifest["gate"]!=gate:
        raise ValueError("Incorrect initial provenance")
    for name in (runtime.TARGET,runtime.OPPONENT):
        if sha256(BUILD/"packages"/name/"bin/brain")!=manifest["packages"][name]["brain"]:
            raise ValueError(("Changed native binary",name))
    if args.stage=="origin":
        for stage in ("qualify","qualify-work"):
            for side in COLORS:
                r=json.loads((BUILD/f"{stage}-00-{side}"/"result.json").read_text())
                if r["build"]!=fingerprint or r["stage"]!=stage:
                    raise ValueError(("Invalid live qualification",stage,side))
    cfg=runpy.run_path(str(BUILD/"packages"/runtime.TARGET/"thp_policy.py"))["configure"](allow_unsupported=False)
    if cfg["disabled"] is not True:
        raise ValueError("Cannot verify memory policy")
    fork=runtime.load_fork(BUILD)
    f=fork.family
    g=f.Game()
    seeds=streams(pair,color,fixture=fixture or live)
    if live:
        seeds=[x+20_000 for x in seeds]
    dest=BUILD/f"{args.stage}-{pair:02d}-{color}"
    dest.mkdir(exist_ok=False)
    receipt=dict(stage=args.stage,color=color,pair=pair,seatSeeds=seeds,build=fingerprint,
                 counts=dict(opportunities=0,busy=0,incomplete=0,complete=0,direct=0),events=[])
    fork.save(dest/"start.json",dict(receipt,thp=cfg))
    try:
        with ExitStack() as scope:
            seats=[make_seat(fork,BUILD,runtime.TARGET if c==color else runtime.OPPONENT,
                   c,s,4 if fixture else 0,scope,SERIAL if fixture else None) for c,s in zip(COLORS,seeds)]
            while True:
                terminal=f.referee.outcome(g.board,g.repetitions)
                if terminal or len(g.trace)>=PLAN["origins"]["maxPlies"]:
                    if fixture or live:
                        raise ValueError("Match ended before qualification")
                    receipt["terminal"]=terminal or ("1/2-1/2","Move limit reached")
                    break
                side=g.seat
                row,failure=f.decide(g,seats)
                if failure:
                    raise ValueError(("Stock prefix forfeit",failure))
                target=side==COLORS.index(color)
                if target and row["decisionSource"]=="search" and not row.get("pairedAudit"):
                    raise ValueError("Missing private-pair audit")
                seq=row["decision"]
                if fixture and target and seq==3:
                    moves=dict(first=row["move"],twin=row["move"])
                    receipt["identityTwins"]=tails(fork,g,seats,row,moves,0.,pair,color,dest,True)
                    break
                if not fixture and target and row.get("pairedMismatch",False):
                    counts=receipt["counts"]
                    counts["opportunities"]+=1
                    if any(s.context is None for s in seats):
                        counts["busy"]+=1
                    else:
                        key=proposal_seed(pair,color,seq)
                        def work():
                            d=cow.compare_moves(fork,seats[side],row,key,PLAN["menus"],PLAN["updates"],g.clocks[side])
                            validate_decision(d,row)
                            return d
                        detail=work()
                        fork.save(dest/f"decision-{seq:04d}.json",detail)
                        if detail["incomplete"]:
                            counts["incomplete"]+=1
                        else:
                            counts["complete"]+=1
                            counts["direct"]+=detail["answers"]["paired"]["directUsed"]
                            if live:
                                twin=work()
                                fork.save(dest/"same-mode-repeated.json",twin)
                                if twin["incomplete"] or twin["stockWorkerSignature"]!=detail["stockWorkerSignature"]:
                                    raise ValueError("Live duplicate failed")
                                check=("proposal","originKey","move","solverMove","published","updates","evaluatorCallsAfter",
                                       "nodesAfter","resolvedAfter","leverage","directUsed","stockMove")
                                for a in ARMS:
                                    if any(twin["answers"][a][k]!=detail["answers"][a][k] for k in check):
                                        raise ValueError(("Same-mode live duplicate changed",a))
                                receipt["qualifiedDecision"]=seq
                                break
                            moves=arm_moves(detail,row)
                            if len(set(moves.values()))>1:
                                ev=dest/f"event-{seq:04d}"
                                ev.mkdir()
                                debit=max(detail["workSeconds"].values())
                                private=json.dumps(g.wire_input[side],separators=(",",":")).encode()
                                origin=dict(seq=seq,ply=len(g.trace),row=row,moves=moves,commonDebit=debit,
                                    postStockClocks=list(g.clocks),privateInputSHA256=hashlib.sha256(private).hexdigest())
                                fork.save(ev/"origin.json",origin)
                                matches=tails(fork,g,seats,row,moves,debit,pair,color,ev)
                                fork.save(ev/"result.json",dict(seq=seq,moves=moves,repeats=matches))
                                receipt["events"].append(seq)
                if f.commit(g,row):
                    raise ValueError("Illegal ordinary stock move")
        cow.gzip_save(dest/"prefix.json.gz",dict(frames=g.frames,trace=g.trace))
        fork.save(dest/"result.json",receipt)
    except Exception as exc:
        if not (dest/"prefix.json.gz").exists():
            cow.gzip_save(dest/"prefix.json.gz",dict(frames=g.frames,trace=g.trace))
        fork.save(dest/"error.json",dict(error=repr(exc),counts=receipt["counts"],events=receipt["events"]))
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["build","qualify","qualify-work","origin"])
    p.add_argument("--pair",type=int,default=0)
    p.add_argument("--color",choices=COLORS)
    opts=p.parse_args()
    if opts.stage=="build":
        installer=HERE/"rc22_candidate/install.py"
        runtime.build_lab(SimpleNamespace(audit=AUDIT,build=BUILD,work_installer=installer,
            installer_sha=sha256(installer),menus=PLAN["menus"],updates=PLAN["updates"]))
    else:
        run(opts)
