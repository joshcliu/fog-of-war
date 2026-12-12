"""Private proposals and separate referee evaluation of unseen counterfactual attacks."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_counteropening.grade_routes import load_roster, SOURCE, TEST
from benchmarks.v6_counteropening.survey import read, BRAIN

HERE=Path(__file__).resolve().parent
OUT=ROOT/"results/local-v6-unseen-attacks-2026-11-21-v1"

def save(name, value):
    with (OUT/name).open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")

def roster():
    historical=[(g.name,g.attacker,g.seed) for g in load_roster(False)]
    test=[]
    for spec in read(TEST/"match-fixtures.json"):
        if spec["arm"]!="control":continue
        d=TEST/"match"/spec["id"]
        receipt=read(d/"receipt.json")
        idx=int(spec["color"]=="black")
        challenger,defender=receipt["commands"][idx],receipt["commands"][1-idx]
        assert "FOW_PRIVATE_RESPONSE=0" in challenger and defender[defender.index("--brain")+1].endswith(BRAIN)
        assert receipt["clock"]==[180,2]
        test.append((str(d.relative_to(ROOT)),spec["color"],spec["seed"]))
    assert len(test)==50 and len({r[2] for r in test})==25
    assert {r[2] for r in test}.isdisjoint(r[2] for r in historical)
    return {"historical":historical,"heldout":test}

def replay(folder):
    return json.loads(gzip.decompress((ROOT/folder/"replay.json.gz").read_bytes()))

def predict(roster,binary):
    lines=[]
    for i,(folder,color,seed) in enumerate(roster):
        frames=replay(folder)["frames"]
        lines.append(f"{i} {int(color=='white')} {len(frames)-1} {seed}")
        for ply,f in enumerate(frames[:-1]):
            move=frames[ply+1]["move"] if ply%2==int(color=="black") else "-"
            lines.append(f[color]+" "+move)
    proc=subprocess.run([binary],input="\n".join(lines)+"\n",text=True,capture_output=True)
    if proc.returncode:raise RuntimeError(proc.stderr)
    chosen={}
    counts=Counter()
    for line in proc.stdout.splitlines():
        i,ply,a,b,gain,n,overflow=line.split()
        folder,color,seed=roster[int(i)]
        counts["turns"]+=1
        counts["nonempty" if int(n) else "empty"]+=1
        counts["afterCompression"]+=int(int(overflow)>0)
        if a!=b:
            counts["changes"]+=1
            chosen.setdefault(folder,dict(ply=int(ply),native=a,alternate=b,gain=float(gain),worlds=int(n),
                                         compressions=int(overflow),color=color,seed=seed))
    return dict(counts=counts,firstChanges=chosen)

def points(result,side):
    if result=="1/2-1/2":return .5
    if result=="*":return None
    assert result in ("1-0","0-1")
    return float((result=="1-0")==side)

def following(board, move, past):
    child=board.copy(stack=False)
    child.push(move)
    key=referee.position_key(child)
    # Only this entry can cause a new repetition.
    outcome=referee.outcome(child,{key:past[key]+1})
    return child,key,outcome

def evaluate_first(board, past, move, side, defender_view, menu, reply):
    child,key,end=following(board,move,past)
    if end:return "immediate "+end[1],points(end[0],side)
    if referee.observation(child,not side)!=defender_view:return "different view", None
    if frozenset(referee.fow_moves(child))!=menu:return "different menu",None
    if reply is None:return "no recorded reply",None
    past[key]+=1
    after,_,end=following(child,reply,past)
    past[key]-=1
    return ("supported "+end[1],points(end[0],side)) if end else ("supported continuing",None)

def first_witness(board,past,played,side,view,menu,reply):
    # Cheap king-geometry filter before the authoritative observation and terminal checks.
    for move in referee.fow_moves(board):
        if move==played:continue
        b=board.copy(stack=False)
        b.push(move)
        if b.king(side) is None or b.king(not side) is None or b.is_attacked_by(not side,b.king(side)):continue
        if reply not in b.generate_pseudo_legal_moves():continue
        b.push(reply)
        k=b.king(not side)
        if k is None or not b.is_attacked_by(side,k):continue
        reason,score=evaluate_first(board,past,move,side,view,menu,reply)
        if reason=="supported King capturable" and score==1:
            return move.uci()

def grade(roster,sealed):
    examples=[]; changes=[]; counts=Counter()
    for folder,color,seed in roster:
        g=replay(folder);frames=g["frames"];side=color=="white"
        result=points(g["result"],side)
        change=sealed["firstChanges"].get(folder)
        witness=False
        b=referee.FowBoard();past=Counter({referee.position_key(b):1})
        for ply,after in enumerate(frames[1:]):
            played=referee.chess.Move.from_uci(after["move"])
            if ply>=10 and b.turn==side and (not witness or (change and change["ply"]==ply)):
                child,_,native_end=following(b,played,past)
                menu=frozenset(referee.fow_moves(child))
                view=after["black" if side else "white"]
                assert view==referee.observation(child,not side)
                reply=referee.chess.Move.from_uci(frames[ply+2]["move"]) if ply+2<len(frames) else None
                if reply:assert not native_end and reply in menu
                if change and change["ply"]==ply:
                    assert played.uci()==change["native"]
                    alternate=referee.chess.Move.from_uci(change["alternate"])
                    assert alternate in referee.fow_moves(b)
                    reason,value=evaluate_first(b,past,alternate,side,view,menu,reply)
                    changes.append(dict(**change,game=folder,reason=reason,points=value,original=result))
                if not witness and reply and ply+3<len(frames):
                    found=first_witness(b,past,played,side,view,menu,reply)
                    if found:
                        examples.append(dict(game=folder,color=color,seed=seed,ply=ply,native=played.uci(),
                                             alternate=found,reply=reply.uci(),original=result))
                        witness=True
            b.push(played);past[referee.position_key(b)]+=1
    assert len(changes)==len(sealed["firstChanges"])
    definitive=[c for c in changes if c["points"] is not None and c["original"] is not None]
    unknown=[c for c in changes if c["points"] is None and c["original"] is not None]
    gains=sum(c["points"]-c["original"] for c in definitive)
    improved={c["seed"] for c in definitive if c["points"]>c["original"]}
    lost=sum(c["points"]==0 and c["points"]<c["original"] for c in definitive)
    records=dict(witnesses=examples,firstChanges=changes)
    summary=dict(seats=len(roster),witnessSeats=len(examples),witnessFamilies=len({x["seed"] for x in examples}),
                 witnessAvailablePoints=sum(1-x["original"] for x in examples if x["original"] is not None),
                 firstChanges=len(changes),familiesChanged=len({x["seed"] for x in changes}),
                 incompleteChanged=sum(c["original"] is None for c in changes),verifiedTerminal=len(definitive),
                 unknown=len(unknown),why=Counter(c["reason"] for c in changes),
                 identifiedGain=gains,improvedFamilies=len(improved),verifiedNewLosses=lost,
                 offlineBounds=[gains-sum(c["original"] for c in unknown),gains+sum(1-c["original"] for c in unknown)],
                 qualifies=len({x["seed"] for x in changes})>=5 and len(improved)>=3 and gains>0 and not lost)
    return records,summary

def main():
    with compute_slot("Blind private proposals and referee audit for hidden attacking moves"):
        OUT.mkdir(exist_ok=False)
        binary=OUT/"probe"
        subprocess.run(["c++","-O3","-std=c++17","-I",str(SOURCE),str(HERE/"probe.cpp"),"-o",str(binary)],check=True)
        rosters=roster()
        for label,r in rosters.items():
            proposals=predict(r,binary)
            save(label+"-predictions.json",proposals)
        summary={}
        for label,r in rosters.items():
            records,summary[label]=grade(r,read(OUT/(label+"-predictions.json")))
            save(label+"-replay-review.json",records)
            print(label,summary[label],flush=True)
        summary["hashes"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
                           [binary,SOURCE/"belief.cpp",Path(__file__),HERE/"probe.cpp",HERE/"design.md"]}
        save("summary.json",summary)

if __name__=="__main__":main()

