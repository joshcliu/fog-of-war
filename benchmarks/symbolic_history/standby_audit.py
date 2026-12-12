"""Compare competitors on two saved crisis panels using private data before grading."""
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.emergency_standby.policy import prepare as plain_prepare
from benchmarks.symbolic_history.policy import Tracker, prepare
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).parent
SEED=117631901
MODES=("plain","sight","history")


def play(panel,binary):
    sealed=[]
    for (path,color),positions in sorted(panel.items()):
        frames=read(ROOT/path)["frames"]
        white=color=="white"
        private=PrivateHistory(white)
        tracker=Tracker(white,binary)
        recent=deque(maxlen=12)
        own=None
        try:
            for i,f in enumerate(frames):
                tracker.observe(f[color],own);own=None
                private.accept(f[color])
                assert not tracker.error
                if i==len(frames)-1 or (i%2==0)!=white:continue
                if i in positions:
                    actual=positions[i]
                    legal=private.legal_moves()
                    baseline,base_note=plain_prepare(private,legal,recent,SEED,float("inf"))
                    if actual.get("archivedStandby"):
                        assert actual["archivedStandby"]==baseline.uci()
                    decision={m:prepare(tracker,m,private,legal,recent,SEED,float("inf")) for m in MODES}
                    assert decision["plain"][0]==baseline
                    sealed.append(dict(path=path,color=color,ply=i,group=actual["group"],played=frames[i+1]["move"],
                                       menu=sorted(m.uci() for m in legal),picks={m:p.uci() for m,(p,_) in decision.items()},
                                       notes={m:n for m,(_,n) in decision.items()}))
                own=frames[i+1]["move"];recent.append(own)
        finally:tracker.close()
    return sealed


def grade(cases):
    total=defaultdict(Counter)
    gains=[]
    for row in cases:
        frames=read(ROOT/row["path"])["frames"]
        board=FowBoard()
        for f in frames[1:row["ply"]+1]:board.push_uci(f["move"])
        white=row["color"]=="white"
        assert observation(board,white)==frames[row["ply"]][row["color"]]
        assert row["menu"]==sorted(m.uci() for m in fow_moves(board))
        fatal={}
        for name,m in {"played":row["played"],**row["picks"]}.items():
            board.push_uci(m);fatal[name]=board.is_attacked_by(not white,board.king(white));board.pop()
        if row["notes"]["history"].get("checkedSafe"):assert not fatal["history"]
        for g in (row["group"],"all"):
            c=total[g];c["turns"]+=1
            for name,loss in fatal.items():c[name+"Fatal"]+=int(loss)
            for name in ("sight","plain"):
                c["gainsOver"+name]+=int(fatal[name] and not fatal["history"])
                c["lossesOver"+name]+=int(not fatal[name] and fatal["history"])
                c["differentFrom"+name]+=int(row["picks"][name]!=row["picks"]["history"])
        if len(set(fatal.values()))>1:gains.append(dict(path=row["path"],ply=row["ply"],color=row["color"],fatal=fatal))
    return dict(summary=dict(total),differingSafety=gains)


def main():
    design=read(HERE/"policy_design.json"); out=ROOT/"results"/design["id"]
    out.mkdir(exist_ok=False)
    src=ROOT/"results/local-symbolic-single-mover-2026-11-18-v1"
    assert read(src/"test.json")["actionGate"]
    older=ROOT/"results/local-private-standby-2026-11-17-v1/replay.json"
    archive=defaultdict(dict)
    for r in read(older)["rows"]:
        archive[r["path"],r["side"]][r["ply"]]=dict(group=r["group"],archivedStandby=r["standby"])
    held=defaultdict(dict)
    index=ROOT/"results/local-private-piece-survival-2026-11-18-v1/games.json"
    for g in read(index):
        if g["split"]!="test":continue
        logs,= (k for k in g["pins"] if k.endswith(".jsonl"))
        for r in map(json.loads,(ROOT/logs).read_text().splitlines()):
            if r["source"]=="emergency":
                held[g["game"]+"/replay.json",g["side"]][r["ply"]]=dict(group="held")
    assert not archive.keys() & held.keys()
    pins=[HERE/"policy_design.json",HERE/"policy.py",Path(__file__),older,index,src/"domains.so",src/"pins.json"]
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in pins})
    for name,panel,n in (("historical",archive,123),("held",held,18)):
        sealed=play(panel,src/"domains.so");assert len(sealed)==n
        save(out/(name+"-choices.json"),sealed)
    reviews={name:grade(read(out/(name+"-choices.json"))) for name in ("historical","held")}
    passed=all(sum(r["summary"]["all"]["gainsOver"+m] for r in reviews.values())>=1 and
               all(r["summary"]["all"]["lossesOver"+m]==0 for r in reviews.values()) for m in ("sight","plain"))
    save(out/"review.json",dict(passed=passed,panels=reviews))
    print(json.dumps(dict(passed=passed,summary={k:v["summary"] for k,v in reviews.items()})))


if __name__=="__main__":
    with compute_slot("paired private symbolic standby policies before one-ply oracle scoring"):main()
