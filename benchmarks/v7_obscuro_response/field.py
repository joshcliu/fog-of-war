"""Compare the specialist's changes with the generic threat and both frozen baselines."""
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_hidden_reply import field as attack
from benchmarks.v7_obscuro_response.build import build, PARENT
field=attack.field

def command(p,s,side,out,dest):
    # 'threat' is the exact first field's combined bot; 'combined' adds the specialist.
    if s["variant"]=="threat" and side==s["color"]:
        argv=field.jobs.actor(p,dest/(side+".jsonl"),s[side+"Seed"],PARENT/"brain",tactical=True)
        return [argv[0],"FOGITOS_HIDDEN_MOBILITY=1","FOGITOS_HIDDEN_REPLY=1",*argv[1:],"--laboratory"]
    return BASE(p,s,side,out,dest)
BASE=attack.command

def summarize(p,stage,rows):
    result=attack.summarize(p,stage,rows)
    result["variantNames"]=p["variantNames"]
    # A win attributed to the specialist must also beat the generic attack on its targets.
    qualifies=("combined" in result["qualifies"] and
        result["panels"]["obscuro"]["contrasts"]["combined-threat"]["delta"]>0)
    result["qualifies"]=["combined"] if qualifies else []
    return result

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(p["id"]), patch.object(field,"build",build),patch.object(field,"fixture",attack.fixtures), \
             patch.object(field,"summarize",summarize),patch.object(field,"__file__",__file__):
            field.run(p,path)
    elif sys.argv[2]=="--lane":
        with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        # The shared audit expects only the two mobility-enabled policy names. Use its
        # native play and then independently inspect the two attack policies' logs.
        import gzip,json
        with patch.object(field,"command",command):field.play(p,Path(sys.argv[2]))
        dest=Path(sys.argv[2]);r=field.read(dest/"audited.json");side=r["color"]
        with gzip.open(dest/(side+".jsonl.gz"),"rt") as stream: logs=[json.loads(l) for l in stream]
        start=len(r["opening"])//2
        body=logs[start:start+r["seats"][side]["turns"]]
        with gzip.open(dest/"replay.json.gz","rt") as stream:g=json.load(stream)
        stats=r["seats"][side]
        def n(key):return sum(bool(t.get(key)) for t in body)
        assert not n("obscuroResponse") or r["variant"]=="combined"
        assert n("hiddenReplyAttempt")==n("obscuroResponse") if r["variant"]=="combined" else not n("obscuroResponse")
        assert not n("hiddenReplyAttempt") or r["variant"] in ("threat","combined")
        assert not n("mobilityCompared") or r["variant"]!="ordinary"
        stats.update(mobilitySwitches=n("mobilitySwitch"),threatSwitches=n("hiddenReplySwitch"),attempts=n("hiddenReplyAttempt"),
                     expired=n("hiddenReplyExpired"),panels=n("hiddenReplyCompared"),
                     switches=sum(bool(t.get("mobilitySwitch") or t.get("hiddenReplySwitch")) for t in body))
        r["decisions"]=[]
        for i,t in enumerate(body,start):
            if not t.get("hiddenReplySwitch"):continue
            ply=2*i+int(side=="black")+1;frames=g["frames"]
            assert t["move"]==frames[ply]["move"]
            reply=frames[ply+1]["move"] if ply+1<len(frames) else None
            r["decisions"].append(dict(ply=ply,move=t["move"],parent=t["hiddenReplyOriginal"],
                predicted=t["hiddenReplyPredicted"],reply=reply,gain=t["hiddenReplyChosenMass"]-t["hiddenReplyBaseMass"],
                terminalOnReply=bool(reply and ply+1==len(frames)-1 and r["points"]==1 and r["forfeit"] is None and "king" in r["reason"].lower())))
        field.save(dest/"audited.json",r)
