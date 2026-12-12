"""Rebuild archived private histories and fork each changed decision with its original matchup."""
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import expert_choice_study as paired
from benchmarks.v7_earned_forks.selection import PARENT, cases_from_logs, digest, read
from benchmarks.v7_earned_forks.outcomes import summarize

live,shared=paired.live,paired.shared
HERE=Path(__file__).resolve().parent


def build_seats(plan,out):
    frozen=ROOT/plan["frozenExperiment"]
    receipt={}
    for label,base in (("baseline",frozen),("directed",PARENT)):
        dest=out/label
        dest.mkdir()
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            src=Path(tmp)/"src"
            shutil.copytree(base/"sources",src)
            if label=="directed":
                brain=src/"brain.cpp"
                code=brain.read_text()
                anchor="while(std::getline(std::cin,line)){"
                assert code.count(anchor)==1
                brain.write_text(code.replace(anchor,anchor+"\n"+(HERE/"ledger_control.inc").read_text()))
            paired.build(src,dest)
        receipt[label]=dict(binary=digest(dest/"brain"),original=digest(base/"brain"),
            sources={p.name:digest(p) for p in (dest/"sources").iterdir()})
    shared.save(out/"build.json",receipt)


def load_case(case):
    d=PARENT/"match"/case["id"]
    with gzip.open(d/"replay.json.gz") as f:
        frames=json.load(f)["frames"]
    logs=[]
    for side in ("white","black"):
        with gzip.open(d/(side+".jsonl.gz")) as f:
            logs.append({t["decision"]:t for t in map(json.loads,f)})
    return frames[:case["ply"]+1],logs


def seat_workers(plan,case,binary_label,rounds,scope,original):
    side=("white","black")[binary_label]
    directed=side==case["side"]
    config="directed" if directed else "baseline"
    base=(PARENT if directed else ROOT/plan["frozenExperiment"]) if original else ROOT/plan["output"]/config
    args=SimpleNamespace(brain=str(base/"brain"),role="candidate",seed=case["seatSeeds"][binary_label],
                         engine=str(ROOT/plan["stockfish"]),rounds=rounds,laboratory=False)
    settings={"FOW_TACTICAL32":"tactical","FOW_STREAMED_SEARCH":"0","FOW_PRIOR_MODEL":str(ROOT/plan["frozenExperiment"]/"model"),
              "FOW_PRIOR_PYTHON":str(ROOT/plan["modelPython"]),"FOW_PRIOR_SCRIPT":str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
              "OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
    if directed:
        settings.update(FOGITOS_EXACT_BELIEF="1",FOGITOS_FRESH_FLOOR="128",FOGITOS_EARNED_SEARCH="directed")
    actors=[]
    with patch.dict(os.environ,settings):
        for role in ("candidate","standby"):
            actor=paired.Worker(args,role,side[0])
            scope.callback(actor.close)
            actors.append(actor)
    return args,actors


def reconstruct(plan,case,fixed,scope,original=False):
    frames,logs=load_case(case)
    game=live.Game()
    seq=[0,0]
    previous=["-","-"]
    actors=[seat_workers(plan,case,s,8 if fixed else 0,scope,original) for s in range(2)]
    receipts=[]
    account=dict(credit=0.,debit=0.)
    focal=int(case["side"]=="black")
    for ply,fr in enumerate(frames):
        who=game.seat
        assert live.end(game) is None
        assert all(game.frames[-1][k]==fr[k] for k in ("board","white","black","ply","move"))
        assert all(abs(a-b)<1e-5 for a,b in zip(game.clocks,fr["clocks"],strict=True))
        for side,color in enumerate(("white","black")):
            game.pending[side].append(fr[color])
        seq[who]+=1
        saved=logs[who][seq[who]]
        bank=saved["bank"]
        assert abs(bank-fr["clocks"][who])<1e-5
        assert (saved["decisionSource"]=="prefix")==(ply<4)
        forced=saved["move"] if ply<4 else "-"
        end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
        views=game.pending[who]
        packet=paired.wire(seq[who],previous[who],forced,bank,end,views)
        game.wire_input[who].extend([*views,str(bank)])
        game.pending[who]=[]
        workers=actors[who][1]
        for actor in workers:actor.send(packet)
        answers=[actor.read(end+15) for actor in workers]
        assert all(a and a["seq"]==seq[who] for a in answers)
        a=answers[0]
        legal={m.uci() for m in live.referee.fow_moves(game.board)}
        assert a["choice"] in legal and answers[1]["choice"] in legal
        assert a["positions"]==saved["positions"],(case["id"],ply,"belief count",a["positions"],saved["positions"])
        if who==focal:
            assert a["combinedBelief"] and a["earnedMode"]=="directed"
            if not fixed:
                account=dict(credit=saved["earnedCreditTotal"],debit=saved["earnedDebitTotal"])
                reply=paired.lab(workers[0],f"LABACCOUNT {account['credit']:.17g} {account['debit']:.17g}")
                assert reply==account
        else:
            assert "earnedMode" not in a
        receipts.append({k:a.get(k) for k in ("choice","positions","overflowUpdates","iterations","rootWorlds","carriedWorlds","strategy")})
        final=ply==case["ply"]
        clocks=case["postDecisionClocks"] if final else frames[ply+1]["clocks"]
        assert clocks[1-who]==fr["clocks"][1-who] and 0<=clocks[who]-2<=bank+1e-5
        game.clocks[who]=clocks[who]-2
        if final:
            assert who==focal and case["native"] in legal and case["expert"] in legal and saved["move"]==case["expert"]
            previous[who]=case["native"]
            break
        actual=frames[ply+1]["move"]
        assert saved["move"]==actual and (forced=="-" or a["choice"]==actual)
        previous[who]="-" if forced!="-" else actual
        assert live.commit(game,{"move":actual}) is None
    seats=[]
    for s,(args,workers) in enumerate(actors):
        seat=live.Seat(live.CONTROL,args,"wb"[s],workers,(seq[s],previous[s]))
        scope.callback(seat.close)
        seats.append(seat)
    return game,seats,receipts,account


def worker(plan,index,fixed,dest):
    case=plan["cases"][index]
    if fixed:
        with ExitStack() as scope:
            _,_,expected,_=reconstruct(plan,case,True,scope,original=True)
    with ExitStack() as scope:
        game,seats,prefix,account=reconstruct(plan,case,fixed,scope)
        if fixed:assert prefix==expected
        shared.save(dest/"endpoint.json",dict(id=case["id"],ply=case["ply"],reconstructed=prefix,account=account,
                    preDecisionClocks=game.frames[-1]["clocks"],postDecisionClocks=case["postDecisionClocks"]))
        # In addition to native state signatures, verify copied search credit before either arm plays.
        clone=live.clone
        def checked_clone(*args):
            copies,signatures=clone(*args)
            assert paired.lab(copies[int(case["side"]=="black")].workers[0],"LABGETACCOUNT")==account
            return copies,signatures
        pairs=[]
        with patch.object(live,"clone",checked_clone):
            for rep,seed in enumerate(case["futureSeeds"][:1] if fixed else case["futureSeeds"]):
                order=["native","expert"]
                random.Random(seed).shuffle(order)
                arms={}
                for tag in order:
                    action=case["expert"] if fixed else case[tag]
                    arms[tag]=paired.continuation(game,seats,case,action,seed,dest,f"r{rep}-{tag}",fixed)
                a,b=arms["native"],arms["expert"]
                assert a["probes"]==b["probes"] and a["postDecisionClocks"]==b["postDecisionClocks"]
                for left,right in zip(a["snapshot"],b["snapshot"],strict=True):
                    assert left["workers"]==right["workers"] and left["seq"]==right["seq"]
                if fixed:
                    assert a["moves"]==b["moves"] and a["outcome"]==b["outcome"] and not a["outcome"].get("failedSide")
                shared.save(dest/f"pair-{rep}.json",dict(seed=seed,order=order,arms=arms))
                pairs.append({k:v["outcome"] for k,v in arms.items()})
    return dict(index=index,id=case["id"],ply=case["ply"],side=case["side"],pairs=pairs)


def run(plan,path):
    assert paired.state()==1
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        assert digest(ROOT/name)==pin,name
    cases,_=cases_from_logs(plan["firstSeed"])
    assert cases==plan["cases"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build_seats(plan,out)
    allocation=shared.hardware(plan["resources"],len(cases))
    lanes=shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    for stage,ids in (("qualification",plan["qualificationIndices"]),("forks",list(range(len(cases))))):
        def one(i,lane):
            dest=out/stage/str(i)
            dest.mkdir(parents=True)
            rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,stage,str(i)],dest/"worker",lane,timeout=5400)
            if rec["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-2200:])
            return dict(ok=True,row=read(dest/"receipt.json"))
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as f:print(json.dumps(row),file=f)
        closed=shared.schedule(ids,lanes,one,publish)
        errors=[r for r in closed if not r["ok"]]
        if errors or len(closed)!=len(ids):
            shared.save(out/"result.json",dict(status="execution failure",stage=stage,errors=errors,closed=len(closed)))
            raise RuntimeError("incomplete "+stage)
        if stage=="forks":
            shared.save(out/"result.json",summarize(plan,[r["row"] for r in closed]))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with paired.compute_slot(plan["id"]):run(plan,path)
    else:
        stage,index=sys.argv[2],int(sys.argv[3])
        assert stage in ("qualification","forks")
        dest=ROOT/plan["output"]/stage/str(index)
        shared.save(dest/"receipt.json",worker(plan,index,stage=="qualification",dest))
