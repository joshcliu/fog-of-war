"""Fork Black's rejected quiet defenses from prospectively observed v7 decisions."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.v8_black_defense import study as parent
from benchmarks.v6_live_forks.controller import replace

live, forks, shared = parent.live, parent.forks, parent.shared


def build(p, out):
    src = out / "sources"
    shutil.copytree(ROOT / p["baseLaboratory"] / "sources", src)
    shutil.copyfile(HERE / "quiet.hpp", src / "quiet.hpp")
    brain = src / "brain.cpp"
    code = replace(brain.read_text(), '#include "black_defense.hpp"',
                   '#include "black_defense.hpp"\n#include "quiet.hpp"')
    hook = '            if(line=="LABACTUAL"){'
    brain.write_text(replace(code, hook, '''
            if(line.rfind("LABQUIET ",0)==0 && bot && !side && !empty){
                std::istringstream request(line.substr(9));
                std::string move; uint64_t seed; double seconds;
                if(!(request>>move>>seed>>seconds) || seconds<=0 || seconds>5)
                    throw std::runtime_error("invalid quiet defense request");
                std::cout<<quiet_defense::probe(bot->belief,move,seed,opt.engine,seconds).json()<<std::endl;
                continue;
            }
''' + hook))
    for source, target in ((brain, "brain"), (HERE/"contract.cpp", "contract")):
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",str(src),
                        str(source),"-o",str(out/target)],check=True)
    shared.save(out/"build.json",dict(binary=shared.sha(out/"brain"),contract=shared.sha(out/"contract"),
                sources={f.name:shared.sha(f) for f in src.iterdir()}))


def check_pawn(p, out):
    with gzip.open(ROOT/p["pawnReplay"]) as f:
        frames=json.load(f)["frames"]
    with gzip.open(ROOT/p["pawnTrace"]) as f:
        turns=[json.loads(l) for l in f]
    # The native contract receives neither the referee board nor White's views or moves.
    wire=[]
    for ply,frame in enumerate(frames[:-1]):
        wire.append("V "+frame["black"])
        if ply%2:
            turn=turns[ply//2]
            wire.append("N "+str(turn["positions"]))
            if ply<len(frames)-2:
                wire.append("M "+turn["move"])
    assert len(turns)==54 and turns[-1]["move"]=="d4e4"
    cmd=[str(out/"contract"),str(ROOT/p["stockfish"])]
    evidence=json.loads(subprocess.check_output(cmd,input="\n".join(wire)+"\n",text=True,timeout=160))
    assert evidence["panel"]==69 and evidence["risk"]==25 and evidence["commonBoards"]==25
    assert evidence["commonSquare"]==21 and evidence["commonPiece"]==0
    assert evidence["quietCovers"]==4 and evidence["status"]=="switch" and evidence["shallowDelta"]<0
    assert evidence["riskByMove"][evidence["alternative"]]==0
    return evidence


def illustration(p,out,dest):
    with gzip.open(ROOT/p["pawnReplay"]) as f:
        frames=json.load(f)["frames"]
    contract=forks.read(out/"qualification/0/receipt.json")["pawn"]
    move=contract["alternative"]
    seed=p["illustrationSeed"]
    case=dict(side="black",prefix=frames[:-1],ply=len(frames)-2,native="d4e4",expert=move,
              futureSeeds=[seed],postDecisionClocks=frames[-1]["clocks"])
    with ExitStack() as scope:
        game,seats,receipts=forks.replay_private_prefix(p,case,out/"brain",0,scope)
        assert receipts[-1]["positions"]==69
        start=time.monotonic()
        decision=forks.lab(seats[1].workers[0],"LABQUIET d4e4 481230001 5")
        elapsed=time.monotonic()-start
        assert decision["risk"]==25 and decision["riskByMove"][move]==0
        game.clocks[1]-=elapsed
        outcomes=parent.compare(game,seats,dict(native="d4e4",defense=move),seed+4,dest)
        return dict(native="d4e4",defense=move,outcomes=outcomes,probe=decision,charged=elapsed,
                    replayNative=receipts[-1]["choice"],privatePrefixPlies=case["ply"])


def run_origin(p,i,dest):
    origin=p["origins"][i]
    seed,opening=origin["seed"],origin["opening"]
    game=live.Game()
    counts=Counter()
    charged=0.
    with ExitStack() as scope:
        seats=[]
        for s,color in enumerate("wb"):
            args=SimpleNamespace(brain=str(ROOT/p["output"]/"brain"),engine=str(ROOT/p["stockfish"]),
                                 seed=seed+1000000*s,rounds=0,role="candidate",laboratory=True,metrics=None)
            seat=live.Seat(live.CONTROL,args,color)
            scope.callback(seat.close)
            seats.append(seat)
        while not (outcome:=live.end(game)):
            ply=len(game.trace)
            if ply<len(opening):
                assert seats[game.seat].gen.send("prefix "+opening[ply]) is None
            row,outcome=live.decide(game,seats)
            if outcome:
                break
            if ply<len(opening):
                assert row["move"]==opening[ply] and row["decisionSource"]=="prefix"
            if (game.seat==1 and ply>=5 and game.clocks[1]>=12 and row["decisionSource"]=="search"
                    and 2<=row["positions"]<=1024 and row["overflowUpdates"]==0 and row["reserveSuccesses"]==0
                    and not row.get("approximateBelief") and all(s.context is not None for s in seats)):
                start=time.monotonic()
                evidence=forks.lab(seats[1].workers[0],f"LABQUIET {row['move']} {seed+17*ply} 1")
                elapsed=time.monotonic()-start
                counts[evidence["status"]]+=1
                charged+=elapsed
                game.clocks[1]-=elapsed
                if game.clocks[1]<=0:
                    game.clocks[1]=0.
                    outcome=game.forfeit("Time forfeit")
                    break
                row["defenseProbe"]=dict(**evidence,seconds=elapsed)
                if evidence["status"]=="switch":
                    assert evidence["panel"]==row["positions"] and evidence["riskByMove"][evidence["alternative"]]==0
                    assert evidence["commonBoards"]>=max(2,(evidence["panel"]+9)//10) and evidence["shallowDelta"]<0
                    moves=dict(native=row["move"],defense=evidence["alternative"])
                    shared.save(dest/"choice.json",dict(ply=ply,origin=origin,decision=row,moves=moves,
                                clockBefore=game.frames[-1]["clocks"],chargedClocks=game.clocks))
                    live.log_game(dest,"prefix",game,dict(reason="private defense selected",result="*"))
                    outcomes=parent.compare(game,seats,moves,seed+2000000,dest)
                    return dict(index=i,seed=seed,enrolled=True,ply=ply,moves=moves,outcomes=outcomes,
                                probes=counts,seconds=charged,commonBoards=evidence["commonBoards"],panel=evidence["panel"])
            outcome=live.commit(game,row)
            if outcome:
                break
        live.log_game(dest,"unforked",game,outcome)
        forks.audit_frames(dict(frames=game.frames,**outcome),800)
        return dict(index=i,seed=seed,enrolled=False,plies=len(game.trace),outcome=outcome,probes=counts,seconds=charged)


def run(p,plan,out):
    assert forks.state()==1
    for file,digest in (p["remoteHashes"]|p["hashes"]).items():
        assert shared.sha(ROOT/file)==digest,file
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan,out/"protocol.json")
    build(p,out)
    allocation=shared.hardware(p["resources"],len(p["origins"]))
    lanes=shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    for stage,indices in (("qualification",[0]),("play",range(-1,len(p["origins"])))):
        def worker(index,lane):
            name="illustration" if index<0 else "forks" if stage=="play" else stage
            dest=out/name/str(max(0,index))
            dest.mkdir(parents=True,exist_ok=False)
            rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(plan),name,str(max(0,index))],
                                         dest/"worker",lane,timeout=3600)
            if rec["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True,row=forks.read(dest/"receipt.json"))
        def publish(entry):
            name=stage if stage!="play" else "illustration" if entry.get("row",{}).get("development") else "forks"
            with (out/(name+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(entry),file=stream)
        completed=shared.schedule(indices,lanes,worker,publish)
        errors=[r for r in completed if not r["ok"]]
        if errors or len(completed)!=len(indices):
            shared.save(out/"failure.json",dict(stage=stage,errors=errors))
            raise RuntimeError("incomplete "+stage)
        if stage=="play":
            field=[r["row"] for r in completed if not r["row"].get("development")]
            assert sorted(r["index"] for r in field)==list(range(len(p["origins"])))
            shared.save(out/"result.json",parent.summary(field,p))


if __name__=="__main__":
    plan=Path(sys.argv[1]).resolve()
    p=forks.read(plan)
    out=ROOT/p["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(p["id"]):
            run(p,plan,out)
    else:
        stage,i=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(i)
        parent.configure(p)
        if stage=="qualification":
            result=dict(pawn=check_pawn(p,out),parity=parent.qualify(p,dest))
        elif stage=="illustration":
            result=dict(development=True,**illustration(p,out,dest))
        else:
            assert stage=="forks"
            result=run_origin(p,i,dest)
        shared.save(dest/"receipt.json",result)
