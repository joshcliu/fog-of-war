"""Audit the Linux CNNs on CPU and measure their forecasts after the actual next observation."""
from collections import defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.private_position_value import network


def encode(views,white,own):
    """Build a single tensor backwards from a transcript without the training memory class."""
    out=np.zeros((30,64),dtype=np.uint8)
    symbols="PNBRQKpnbrqk" if white else "pnbrqkPNBRQK"
    for square in range(64):
        dest=square if white else square^56
        for age,view in enumerate(reversed(views)):
            piece=view[square]
            if piece=="?":continue
            if age==0:
                out[24,dest]=255
                if piece!="-":out[symbols.index(piece),dest]=255
            else:
                weight=round(255*np.exp(-age/12.))
                out[25,dest]=weight
                if piece!="-":out[12+symbols.index(piece),dest]=weight
            break
    if own:
        for channel,text in [(26,own[:2]),(27,own[2:4])]:
            sq=ord(text[0])-97+8*(int(text[1])-1)
            out[channel,sq if white else sq^56]=255
    out[28]=round(255*min(len(views)-1,160)/160)
    out[29]=255 if white else 0
    return out.reshape(30,8,8)


def validate(folder,plan):
    assert read(folder/"protocol.json")==plan
    design=read(ROOT/plan["designPlan"])
    supply=read(folder/"supply.json")
    original=read(folder/"result.json")
    sealed=read(folder/"sealed-action-values.json")
    assert sha(folder/"sealed-action-values.json")==original["actionPredictionSha256"]
    sources=read(ROOT/plan["leaves"])
    archive=read(ROOT/plan["archivePlan"])
    images=[];paths={};actual={};branch_records={}
    for c in archive["cases"].values():
        name=c["id"];data=sources[name];views=data["private"]["observations"]
        white=c["side"]=="white"
        for a,leaves in data["actions"].items():
            bucket=[]
            for leaf in leaves:
                if "exact" in leaf:
                    bucket.append((None,leaf["exact"]))
                else:
                    i=len(images); images.append(encode(views+leaf["views"],white,a));bucket.append((i,None))
            paths[name,a]=bucket
    assert len(images)==supply["counterfactualObservations"]
    for j in archive["jobs"]:
        c=archive["cases"][str(j["parent"])];name=c["id"];side=c["side"]
        a=c["actions"][j["action"]]
        origin=ROOT/archive["output"]/f"branch-{j['index']:04d}"
        result=read(origin/"result.json"); assert result["job"]==j and result["status"]=="complete"
        y=.5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(side=="white"))
        branch_records[j["index"]]=(name,j["opponent"],a,y)
        if result["plies"]<=2:
            actual[j["index"]]=(None,y)
        else:
            seen=[]
            with (origin/side/"private-rpc.jsonl").open() as stream:
                for line in stream:
                    row=json.loads(line)
                    if row["direction"]=="input" and row["value"].get("op")=="observe":
                        seen.append(row["value"]["observation"])
                        if len(seen)==2:break
            assert len(seen)==2
            i=len(images)
            images.append(encode(sources[name]["private"]["observations"]+seen,side=="white",a))
            actual[j["index"]]=(i,None)
    validation=read(folder/"validation-games.json")
    starts=len(images);test_ends=[];test_labels=[]
    for item in validation:
        g=read(ROOT/item["path"]);views=[[],[]];previous=[None,None]
        for i,frame in enumerate(g["frames"][:-1]):
            for s,k in enumerate(("white","black")):views[s].append(frame[k])
            seat=i%2
            if i>=8:
                images.append(encode(views[seat],seat==0,previous[seat]))
                test_labels.append(.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")==(seat==0)))
            previous[seat]=g["frames"][i+1]["move"]
        test_ends.append(len(images)-starts)
    assert len(images)-starts==supply["validationPlies"]
    x=torch.from_numpy(np.stack(images)).float()/255.
    def val(row,values):
        idx,v=row
        return v if idx is None else float(values[idx])
    maximum_forecast_error=0.;max_brier_error=0.
    analysis={}; predictions={}
    for arm in ("current","memory"):
        batch=x.clone()
        if arm=="current":batch[:,12:24]=0;batch[:,25:28]=0
        members=[]
        for seed in design["trainingSeeds"]:
            parent=folder/f"{arm}-{seed}"
            f=parent/"model.pt";assert sha(f)==read(parent/"checkpoint.json")["sha256"]
            net=network().eval();net.load_state_dict(torch.load(f,map_location="cpu",weights_only=True))
            with torch.inference_mode():
                v=np.concatenate([net(t).flatten().sigmoid().numpy() for t in batch.split(192)])
            members.append(v)
        v=np.mean(members,axis=0,dtype=np.float64)
        for (name,a),leaves in paths.items():
            score=np.mean([val(z,v) for z in leaves])
            maximum_forecast_error=max(maximum_forecast_error,abs(score-sealed[arm][name][a]))
        prev=0;labels=np.array(test_labels)
        for gi,end in enumerate(test_ends):
            error=np.mean((v[starts+prev:starts+end]-labels[prev:end])**2)
            max_brier_error=max(max_brier_error,abs(error-validation[gi]["brier"][arm]))
            prev=end
        output={}
        for opp in archive["opponents"]:
            summary={}
            for subset in ("all","nonterminalAfterTwo"):
                by_move=defaultdict(list);future=[];simulated=[];outcomes=[]
                for k,(name,defender,a,y) in branch_records.items():
                    if defender!=opp or (subset=="nonterminalAfterTwo" and actual[k][0] is None):continue
                    f=val(actual[k],v);s=sealed[arm][name][a]
                    future.append(f);simulated.append(s);outcomes.append(y)
                    by_move[name,a].append((f,s,y))
                def mse(estimated,target):
                    return float(np.mean((np.array(estimated)-target)**2))
                # A hindsight ruler. Each move's mean future forecast depends on the
                # actual opponent reply and is therefore unavailable before our action.
                pts=0.;eligible=0
                for c in archive["cases"].values():
                    if not all(len(by_move[c["id"],a])==archive["repeats"] for a in c["actions"]):continue
                    values={a:np.mean(by_move[c["id"],a],axis=0) for a in c["actions"]}
                    pick=min(values,key=lambda a:(-values[a][0],a!=c["policy"]["native"],a))
                    pts+=float(values[pick][2]);eligible+=1
                summary[subset]=dict(branches=len(outcomes),simulatedBrier=mse(simulated,outcomes),
                          actualSuccessorBrier=mse(future,outcomes),actualSuccessorChosenPoints=pts,eligibleOrigins=eligible)
            output[opp]=summary
        analysis[arm]=output
    assert maximum_forecast_error<2e-5 and max_brier_error<2e-5
    return dict(verifiedCheckpoints=4,privateSimulatedObservations=supply["counterfactualObservations"],
        independentlyEncodedValidationDecisions=len(test_labels),maximumForecastDiscrepancy=maximum_forecast_error,
        maximumPerGameBrierDiscrepancy=max_brier_error,terminalBranches=len(actual),
        retrospectiveActualSuccessorDiagnostic=analysis,source=sha(Path(__file__)))


if __name__=="__main__":
    plan=read(Path(sys.argv[1]));out=ROOT/plan["output"]
    with compute_slot("independent private value CNN replay"):
        torch.set_num_threads(2)
        result=validate(out,plan)
        target=out/"independent-replay.json"
        if target.exists():assert read(target)==result
        else:save(target,result)
        print(json.dumps(result))
