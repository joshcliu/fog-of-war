"""Score locked choices and audit ray predictions against different hidden realities."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

import chess
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.paired_ray_trainer import PLAN,targets,twin_inputs
from benchmarks.submission_composition.study import read,save,sha
from research.paired_consequences import ConsequencePolicy,PrivateLines


def independent_targets(board,move):
    """Enumerate actual opponent captures and require their path to cross the source."""
    side=board.turn
    after=board.copy(stack=False)
    after.push(move)
    if after.king(not side) is None:
        return set()
    hits=set()
    for reply in fow_moves(after):
        t=reply.to_square
        victim=after.piece_at(t)
        if not victim or victim.color!=side or victim.piece_type not in (chess.KING,chess.QUEEN,chess.ROOK):
            continue
        if board.piece_at(t)!=victim or after.piece_type_at(reply.from_square) not in (chess.BISHOP,chess.ROOK,chess.QUEEN):
            continue
        if chess.between(reply.from_square,t) & chess.BB_SQUARES[move.from_square]:
            hits.add(t)
    return hits


def physical_board(plan,case):
    board=FowBoard()
    for row in read(ROOT/plan["discovery"]/case["id"]/"prefix.json"):
        board.push_uci(row["move"])
    return board


def ray_panel(twins,choices,policy):
    rows=[]
    details=[]
    counts=Counter()
    for sealed in choices:
        f=sealed["family"]
        c, private, pkt,_=twin_inputs(twins,f)
        side=c["side"]=="white"
        positions=[physical_board(twins,twins["cases"][str(2*f+i)]) for i in range(2)]
        assert positions[0].board_fen()!=positions[1].board_fen()
        views=private["observations"]
        again, values=policy.choose(views,side,c["native"],c["actions"])
        assert again==sealed["moves"] and values==sealed["values"]
        actor=PrivateLines(views,side)
        roots=[FowBoard(fen) for fen in pkt["row"]["roots"][:32]]
        assert all(observation(b,side)==views[-1] for b in positions+roots)
        root_legal=[set(fow_moves(b)) for b in roots]
        menus=[set(m.uci() for m in fow_moves(b)) for b in positions]
        assert menus[0]==menus[1]==set(pkt["legal"])
        for action in sorted(pkt["legal"]):
            move=chess.Move.from_uci(action)
            counts["familyActions"]+=1
            real=[targets(b,move) for b in positions]
            assert real==[independent_targets(b,move) for b in positions]
            candidates=actor.rays(action)
            assert set.union(*real).issubset(r.target for r in candidates)
            support=[targets(b,move) for b,legal in zip(roots,root_legal) if move in legal]
            if not support:
                counts["noSearchWorldForAction"]+=1
            for ray in candidates:
                labels=[int(ray.target in t) for t in real]
                if ray.certain:
                    assert labels==[1,1]
                freq=None if not support else sum(ray.target in x for x in support)/len(support)
                rows.append(dict(family=f,action=action,square=chess.square_name(ray.target),
                                 certain=ray.certain,p=policy.line.probability(ray),worlds=len(support),
                                 sampled=freq,y=labels,offered=action in c["actions"]))
            if action in c["actions"]:
                details.append(dict(family=f,action=action,exposes=[[chess.square_name(s) for s in sorted(r)] for r in real]))
    return rows,details,counts


def grade_rays(rows,base,seed):
    relevant=[r for r in rows if not r["certain"]]
    supported=[r for r in relevant if r["sampled"] is not None]
    y=np.array([r["y"] for r in supported])
    x=np.array([[base,r["p"],r["sampled"]] for r in supported])
    errors=((x[:,None,:]-y[:,:,None])**2).mean(axis=1)
    fam=np.array([r["family"] for r in supported])
    ids=np.unique(fam)
    sums=np.stack([errors[fam==i].sum(axis=0) for i in ids])
    n=np.array([(fam==i).sum() for i in ids])
    idx=np.random.default_rng(seed).integers(len(ids),size=(10000,len(ids)))
    draws=sums[idx].sum(axis=1)/n[idx].sum(axis=1)[:,None]
    return dict(uncertain=len(relevant),supported=len(supported),certain=len(rows)-len(relevant),
                heldFamiliesWithScoredRays=len(ids),outcomes=y.size,positive=int(y.sum()),
                physicalPairsDiffer=int((y[:,0]!=y[:,1]).sum()),rates=x.mean(axis=0).tolist(),
                brier=errors.mean(axis=0).tolist(),brierDiffVsConstantCI=np.quantile(draws[:,1]-draws[:,0],[.025,.975]).tolist(),
                brierDiffVsRootsCI=np.quantile(draws[:,1]-draws[:,2],[.025,.975]).tolist(),
                offeredUncertain=sum(r["offered"] for r in relevant))


def read_returns(design,plan):
    supplement=read(ROOT/design["supplement"])
    stop=read(ROOT/supplement["stopAudit"])
    assert stop["failed"]==[66] and supplement["jobs"]==plan["jobs"] and supplement["cases"]==plan["cases"]
    table=np.full((32,2,2,2,2),np.nan)
    samples={}
    pins={}
    for p,indices in ((plan,stop["completed"]),(supplement,supplement["unstarted"])):
        root=ROOT/p["output"]
        assert read(root/"protocol.json")==p
        for i in indices:
            job=p["jobs"][i]; assert job["index"]==i
            c=p["cases"][str(job["parent"])]
            result=root/f"branch-{i:04d}"/"result.json"
            r=read(result)
            assert r["job"]==job and r["status"]=="complete"
            pos=(c["family"],p["opponents"].index(job["opponent"]),c["variant"],job["repeat"],job["action"])
            assert np.isnan(table[pos])
            table[pos]=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(c["side"]=="white"))
            samples[pos]=result.parent
            pins[str(result.relative_to(ROOT))]=sha(result)
    assert np.isnan(table).sum()==1 and len(samples)==511
    return table,samples,pins


def compare(table,choices,seed):
    methods=["native","direct","terminalRays","futureRays","paired"]
    used=np.array([[0]+[r["actions"].index(r["moves"][k]) for k in methods[1:]] for r in choices])
    switched=np.flatnonzero(used[:,-1])
    ids=np.arange(len(choices)); bounds=[]
    indices=np.random.default_rng(seed).integers(len(ids),size=(10000,len(ids)))
    for missing in (0.,1.):
        t=np.nan_to_num(table,nan=missing)
        scores=np.stack([t[ids,:,:,:,c].mean(axis=(2,3)) for c in used.T],axis=2)
        d=scores[:,:,-1,None]-scores[:,:,:2]
        boot=d.mean(axis=1)[indices].mean(axis=1)
        intervals=np.quantile(boot,[.025,.975],axis=0).T
        gains=d.mean(axis=(0,1))
        advantage=t[:,:,:,:,1].mean(axis=(1,3))-t[:,:,:,:,0].mean(axis=(1,3))
        per_family=scores[:,:,-1]-scores[:,:,0]
        bounds.append(dict(missing=missing,points=(scores.sum(axis=0)*4).tolist(),mean=gains.tolist(),
                           intervals=intervals.tolist(),byDefender=per_family.mean(axis=0).tolist(),
                           hiddenPreferenceFlips=int((advantage.prod(axis=1)<0).sum()),
                           changes=[dict(family=int(f),byOpponent=per_family[f].tolist(),
                                         byWorld=advantage[f].tolist()) for f in switched],
                           qualified=bool(len(switched)>=6 and min(intervals[:,0])>0 and min(per_family.mean(axis=0))>=0)))
    return dict(methods=methods,switches=dict(zip(methods,map(int,used.sum(axis=0)))),bounds=bounds)


def main():
    design=read(PLAN)
    out=ROOT/"results"/design["id"]
    seal=read(out/"seal.json")
    for key,filename in (("weights","model.json"),("choices","choices.json"),("pins","pins.json")):
        assert sha(out/filename)==seal[key]
    for name,v in read(out/"pins.json").items():
        assert sha(ROOT/name)==v,name
    choices=read(out/"choices.json")
    twins=read(ROOT/design["twins"])
    weights=read(out/"model.json")
    policy=ConsequencePolicy(weights)
    rows,details,counts=ray_panel(twins,choices,policy)
    table,samples,pins=read_returns(design,twins)
    ret=compare(table,choices,design["seed"])
    ray_stats=grade_rays(rows,weights["line"]["uncertainBaseRate"],design["seed"]+1)
    examples=[]
    changes=ret["bounds"][0]["changes"]
    if changes:
        ranked=sorted(changes,key=lambda r:(sum(r["byOpponent"]),r["family"]))
        for change in (ranked[0],ranked[-1]):
            f=change["family"]; c=twins["cases"][str(2*f)]
            sample={}
            for a in (0,1):
                for v in (0,1):
                    folder=samples.get((f,0,v,0,a))
                    if folder:
                        moves=[json.loads(s)["move"] for s in (folder/"moves.jsonl").read_text().splitlines()]
                        sample[f"world{v}action{a}"]=moves[:6]
            examples.append(dict(family=f,side=c["side"],ply=c["ply"],actions=c["actions"],gains=change,continuations=sample))
    save(out/"ray-audit.json",rows)
    save(out/"return-pins.json",pins)
    save(out/"examples.json",examples)
    result=dict(returns=ret,rays=ray_stats,counts=counts,completed=len(samples),examples=examples,
                selectedRayRecords=[r for r in details if any(r["exposes"])],
                qualified=all(b["qualified"] for b in ret["bounds"]),seal=sha(out/"seal.json"),
                grader=sha(Path(__file__).resolve()),terminalSources=sha(out/"return-pins.json"))
    save(out/"review.json",result)
    print(json.dumps(dict(rays=ray_stats,counts=counts,switches=ret["switches"],bounds=[{k:v for k,v in r.items()
        if k!="changes"} for r in ret["bounds"]],examples=examples)))


if __name__=="__main__":
    with compute_slot("Grade locked paired action choices across hidden twins"):
        main()
