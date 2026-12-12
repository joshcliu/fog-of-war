"""Verify a sealed plan by explicit referee play on every published world and actual ledger."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_repetition.cycle_study import grades
from benchmarks.misty_repetition.reset_study import PLAN as RESET_PLAN
from benchmarks.misty_repetition.one_hidden_study import PLAN as WIDE_PLAN
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,observation,fow_moves,position_key,outcome
from research.reset_king_proof import reconstruct
from time import monotonic


def walk(b,ledger,actor,policy,first_view=None,sequence=()):
    end=outcome(b,ledger)
    if end:
        assert end[0]==("1-0" if actor else "0-1")
        return [list(sequence)]
    assert len(sequence)<4
    menu=fow_moves(b)
    if b.turn==actor:
        if not sequence:
            action=policy["move"]
        else:
            current=observation(b,actor)
            options=[a for v,w,a in policy["replies"] if (v,w)==(first_view,current)]
            assert len(options)==1
            action=options[0]
        menu=[m for m in menu if m.uci()==action]
        assert len(menu)==1
    lines=[]
    for m in menu:
        b.push(m);key=position_key(b);ledger[key]+=1
        after=observation(b,actor) if not sequence else first_view
        lines+=walk(b,ledger,actor,policy,after,sequence+(m.uci(),))
        ledger[key]-=1;b.pop()
    return lines


def views(spec):
    board=FowBoard();frames=read(ROOT/spec["path"])["frames"]
    for i,f in enumerate(frames):
        assert f["ply"]==i
        for side,actor in (("white",True),("black",False)):
            assert observation(board,actor)==f[side]
        if i<len(frames)-1:board.push_uci(frames[i+1]["move"])
    return 2*len(frames)


def main():
    cp=Path(__file__).with_name("cycle_forecast.json")
    cycle=ROOT/"results"/read(cp)["id"]
    panels=read(cycle/"roster.json");keyed={r["id"]:r for r in panels}
    result=read(cycle/"review.json");labels=read(cycle/"labels.json");model=read(cycle/"model.json")
    assert sha(cycle/"model.json")==result["modelSha"] and sha(cycle/"decisions.json")==result["selectionSha"]
    assert sha(cycle/"labels.json")==result["labelsSha"]
    for name,saved in result["scores"].items():
        assert grades([r for r in labels if r["split"]==name],keyed,model,read(cp)["seed"])==saved
    with ProcessPoolExecutor(4) as pool:
        checked=sum(pool.map(views,panels,chunksize=4))
    report=dict(checkedPrivateFrames=checked,panels={})
    for protocol in (RESET_PLAN,WIDE_PLAN):
        p=read(protocol);folder=ROOT/"results"/p["id"]
        assert p==read(folder/"protocol.json")
        saved=read(folder/"review.json")
        assert all(sha(ROOT/k)==h for k,h in read(folder/"pins.json").items())
        entries=read(folder/"sealed.json")
        small=protocol==RESET_PLAN
        if not small:
            keyed={r["id"]:r for r in read(folder/"roster.json")}
            entries=[dict(**r,id=g["id"]) for g in entries for r in g["rows"]]
        checks=[]
        for r in entries:
            if not r.get("policy"):
                continue
            spec=keyed[r["id"]];frames=read(ROOT/spec["path"])["frames"]
            actor=r["white"];side="white" if actor else "black";i=r["ply"]
            actual=FowBoard();ledger=Counter({position_key(actual):1})
            for f in frames[1:i+1]:
                actual.push_uci(f["move"]);ledger[position_key(actual)]+=1
            paths=walk(actual,ledger,actor,r["policy"])
            if small:
                ob=[f[side] for f in frames[:i+1]]
                acts={j:frames[j+1]["move"] for j in range(int(not actor),i,2)}
                states,why,_=reconstruct(actor,ob,acts,r["anchor"],monotonic()+5)
                assert why=="complete" and any(position_key(b)==position_key(actual) for b,_ in states)
            else:
                states=[(FowBoard(fen),Counter()) for fen in r["support"]]
                assert all(b.is_capture(b.parse_uci(r["policy"]["move"])) or
                           b.piece_at(b.parse_uci(r["policy"]["move"]).from_square).piece_type==1 for b,_ in states)
            leaves=sum(len(walk(b,count,actor,r["policy"])) for b,count in states)
            checks.append(dict(id=r["id"],ply=i,worldHistories=len(states),
                               terminalPathsAcrossHistories=leaves,actualPaths=paths))
        report["panels"][p["id"]]=checks
    save(cycle/"proof-review.json",report)
    print(checked,[(k,len(v)) for k,v in report["panels"].items()])


if __name__=="__main__":
    with compute_slot("independent referee audit of private repetition and winning plans"):
        main()
