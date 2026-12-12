"""Freeze two indistinguishable worlds per private decision and both move interventions."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.reply_frequency.study import digest
from benchmarks.reply_frequency.supply import siblings
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, observation, position_key

NAME="sketch5-king-information-returns-2026-11-14-v1"
INPUT="results/local-king-information-2026-11-14-v1"
DISCOVERY="results/local-king-information-worlds-2026-11-14-v1"
TEMPLATE="benchmarks/plans/sketch5-eight-queen-worlds-2026-11-14-v1.json"


def freeze_world(frames, proposal, reply, index, alternate):
    side=proposal["side"]
    ply=proposal["ply"]
    fen=FowBoard()
    prefix=[]
    observations={"white":[],"black":[]}
    own_moves={"white":{},"black":{}}
    for t in range(ply+1):
        for color in observations:
            observations[color].append(observation(fen,color=="white"))
        assert observations[side][-1]==frames[t][side]
        if t==ply:
            break
        color="black" if t%2 else "white"
        move=reply if t==ply-1 else frames[t+1]["move"]
        elapsed=frames[t]["clocks"][t%2]+2.-frames[t+1]["clocks"][t%2]
        prefix.append(dict(move=move,elapsed=elapsed))
        own_moves[color][str(t)]=move
        fen.push_uci(move)
    parent=ROOT/DISCOVERY/f"parent-{index:03}"
    save(parent/"prefix.json",prefix)
    for seat,color in enumerate(("white","black")):
        save(parent/(color+"-private.json"),dict(side=color,ownMoves=own_moves[color],
                        observations=observations[color],clock=frames[ply]["clocks"][seat]))
    case=dict(index=index,id=parent.name,side=side,ply=ply,actions=proposal["actions"],originGame=proposal["source"],
        originSeed=proposal["seed"],originOpponent=proposal["opponent"],sibling=alternate,lastOpponentMove=reply,
        rootSeconds=frames[ply]["clocks"][ply%2]+2.-frames[ply+1]["clocks"][ply%2])
    rebuilt,_,_,_=position(dict(discovery=DISCOVERY),case)
    assert position_key(rebuilt)==position_key(fen)
    return case,{str(f.relative_to(ROOT)):sha(f) for f in parent.iterdir()}


def run():
    offline=read(ROOT/INPUT/"protocol.json")
    assert read(ROOT/INPUT/"result.json")["supply"]["passed"]
    source=read(ROOT/offline["supplyPlan"])
    pins=read(ROOT/INPUT/"supply-source-pins.json")
    sample=read(ROOT/INPUT/"native-choices.json")
    selected=[]
    families=set()
    histories=set()
    colors=Counter()
    for proposal in sorted(sample,key=lambda c:digest(["12031001",c["history"]])):
        side=proposal["side"]
        family=proposal["opponent"],proposal["seed"]
        if colors[side]>=4 or family in families or proposal["history"] in histories:
            continue
        file=ROOT/source["output"]/proposal["source"]/"game/replay.json"
        assert sha(file)==pins[str(file.relative_to(ROOT))]
        frames=read(file)["frames"]
        sib=siblings(frames,{"color":side},proposal)
        assert sib["history"]==proposal["history"]
        if not sib["chosenReply"]:
            continue
        selected.append((proposal,frames,sib["chosenReply"]))
        families.add(family)
        histories.add(proposal["history"])
        colors[side]+=1
        if len(selected)==8:
            break
    selection=dict(count=len(selected),colors=colors,games=[c["source"] for c,_,_ in selected],
                   passed=len(selected)>=6 and min(colors.get(s,0) for s in ("white","black"))>=2)
    save(ROOT/DISCOVERY/"selection.json",selection)
    if not selection["passed"]:
        print(selection);return
    old=read(ROOT/TEMPLATE)
    plan={k:old[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds","wallSeconds","resourceProfile","gpus","runner")}
    hashes={k:v for k,v in old["hashes"].items() if k.endswith(".py") or k==plan["rosterPlan"]}
    for f in [TEMPLATE,"benchmarks/king_information/register.py","benchmarks/reply_frequency/supply.py",
              "benchmarks/reply_frequency/study.py","benchmarks/king_information/policy.py",
              INPUT+"/native-choices.json",INPUT+"/result.json",INPUT+"/protocol.json",DISCOVERY+"/selection.json"]:
        hashes[f]=sha(ROOT/f)
    remote={k:v for k,v in old["remoteHashes"].items() if k.startswith(plan["payload"]+"/") or "installation-manifest" in k}
    cases={};jobs=[]
    for proposal,frames,alternate in selected:
        path=source["output"]+"/"+proposal["source"]+"/game/"
        for name in ("replay.json","candidate.jsonl"):
            remote[path+name]=pins[path+name]
        for world,reply in enumerate((frames[proposal["ply"]]["move"],alternate)):
            i=len(cases)
            case,files=freeze_world(frames,proposal,reply,i,bool(world))
            cases[str(i)]=case;hashes.update(files)
            for rep in range(2):
                for opponent in ("release","misty-resolve"):
                    for action in (0,1):
                        jobs.append(dict(parent=i,repeat=rep,opponent=opponent,action=action,seed=120310100+16*i+4*rep))
    random.Random(120310099).shuffle(jobs)
    for index,job in enumerate(jobs): job["index"]=index
    plan.update(id=NAME,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+NAME,
                discovery=DISCOVERY,resources=dict(maximumWorkers=32),cases=cases,jobs=jobs,hashes=hashes,remoteHashes=remote,
                diagnosticOnly=True,design="Compare the native runner-up gaining at least a quarter bit about the enemy king with the actual native choice. Sealed private proposals first, deterministic family-balanced origin selection, factual position and one alternate last reply matching every acting view and the legal move menu. Fresh continuation seeds, 180+2 authentic clocks, two repeats per opponent/move/world. Report natural and alternative-world results separately with equal originating-history weights. Require all cases fully terminal, positive factual paired family 95% interval lower bound for each opponent and nonnegative mean alternate-world gain for both opponents before full-game validation. Retain ambiguous and adverse results. A single game family contributes at most once to any resampling unit. No refit or reroll.")
    save(ROOT/"benchmarks/plans"/(NAME+".json"),plan)
    print(selection,len(jobs))

if __name__=="__main__":
    with compute_slot("lock fresh matched continuations on eight private king-information decisions"):
        run()
