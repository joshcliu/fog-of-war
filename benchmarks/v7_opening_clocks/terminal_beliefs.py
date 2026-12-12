"""Census immediate king danger on two seats of the completed clock study."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import tempfile

from benchmarks.greek_gift_model.knight_belief_endings import MAX_POOL, SOURCE
from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save
from benchmarks.v6_live_forks.controller import replace
from referee import FowBoard, fow_moves, observation

DESIGN = Path(__file__).with_name("terminal_belief_protocol.json")
ORIGINAL = ROOT/"benchmarks/greek_gift_model/exact_reply_risks.cpp"


def build(tmp):
    # Generalize only the audited color of the original private enumerator.
    src=replace(ORIGINAL.read_text(),"int main() {",'''int main(int argc, char** argv) {
    if(argc != 2 || (std::string(argv[1]) != "white" && std::string(argv[1]) != "black")) return 8;
    const bool side = std::string(argv[1]) == "white";''')
    for a,b in (("Pool pool(true,","Pool pool(side,"),("if (!board.turn)","if (board.turn != side)"),
                ("moves(board, true,","moves(board, side,"),("next.colors[true]","next.colors[side]"),
                ("next.colors[false]","next.colors[!side]"),("__builtin_ctzll(king), false","__builtin_ctzll(king), !side")):
        src=replace(src,a,b)
    cpp=tmp/"both.cpp"
    cpp.write_text(src)
    exe=tmp/"both"
    subprocess.run(["c++","-O3","-std=c++17","-I",str(SOURCE),str(cpp),"-o",str(exe)],check=True)
    return exe,hash_file(cpp)


def miss_probability(total, danger):
    n=min(32,total)
    if n>total-danger:
        return 0.
    return math.prod((total-danger-i)/(total-i) for i in range(n))


def inspect(folder, side, rows, comparison, exe):
    with gzip.open(folder/"replay.json.gz","rt") as f:
        replay=json.load(f)
    frames=replay["frames"]
    actor=side=="white"
    board=FowBoard()
    turns,queries,truth={},[],{}
    for ply,frame in enumerate(frames[:-1]):
        if ply:
            board.push_uci(frame["move"])
        assert frame["ply"]==ply and observation(board,actor)==frame[side]
        queries.append("view "+frame[side])
        if board.turn!=actor:
            continue
        i=ply//2
        row=rows[i]
        move=frames[ply+1]["move"]
        assert move==row["move"]
        queries.append("count "+str(row["positions"]))
        if i in (comparison,len(rows)-1):
            tag="comparison" if i==comparison else "loss"
            queries.append("query "+tag)
            truth[tag]=board.board_fen()
            # This command counts matches after the query; it cannot change the pool.
            queries.append("audit "+truth[tag])
            turns[tag]=dict(move=move,turn=i+1,pool=row["positions"],legal=sorted(m.uci() for m in fow_moves(board)),
                            policy=row["strategy"],roots=row["rootWorlds"],bank=row["bank"],searchSeconds=row["searchSeconds"])
        if i!=len(rows)-1:
            queries.append("move "+move)
    assert len(turns)==2 and board.turn==actor
    proc=subprocess.run([exe,side],input="\n".join(queries)+"\n",capture_output=True,text=True)
    if proc.returncode:
        raise RuntimeError(f"{folder.name} exact enumeration returned {proc.returncode}: {proc.stderr[-300:]}")
    lines=proc.stdout.splitlines()
    assert len(lines)==4
    for header,placement in zip(lines[::2],lines[1::2]):
        key,n,*items=header.split()
        t=turns[key]
        counts={move:int(count) for move,count in (item.split("=") for item in items)}
        assert int(n)==t["pool"] and sorted(counts)==t.pop("legal")
        assert placement.startswith("placements ") and int(placement.split()[1])>0
        risk=counts[t["move"]]
        t.update(truePlacementCount=int(placement.split()[1]),counts=counts,danger=risk,fraction=risk/int(n),
                 minDanger=min(counts.values()),uniformMiss=miss_probability(int(n),risk),
                 safeMoves=sum(v==0 for v in counts.values()),
                 safePolicyMass=sum(v for k,v in t["policy"].items() if v and counts[k]==0))
    assert turns["loss"]["danger"]>0
    return turns


def describe(rows,key):
    rr=[r[key] for r in rows]
    if not rr:
        return dict(games=0)
    return dict(games=len(rr),fractionMedian=median(r["fraction"] for r in rr),
                missAtMost5=sum(r["uniformMiss"]<=.05 for r in rr),missAtLeast50=sum(r["uniformMiss"]>=.5 for r in rr),
                completelySafeOption=sum(r["safeMoves"]>0 for r in rr),playedRiskFree=sum(r["danger"]==0 for r in rr),
                safeOptionZeroPolicy=sum(r["safeMoves"]>0 and r["safePolicyMass"]==0 for r in rr))


def main():
    study=ROOT/"results"/read(DESIGN)["study"]
    ends=read(study/"terminal-clock-review.json")
    dest=study/"terminal-private-belief-audit"
    dest.mkdir(exist_ok=False)
    save(dest/"protocol.json",read(DESIGN))
    groups={}
    with tempfile.TemporaryDirectory() as tmp:
        exe,pin=build(Path(tmp))
        for arm,games in ends["cases"].items():
            valid=[]
            excluded=Counter()
            for case in games:
                name,side=case["id"],case["color"]
                folder=study/"match"/name
                with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
                    rows=[json.loads(l) for l in f]
                if case["source"]!="search" or any(r["decisionSource"]!="search" for r in rows):
                    excluded["missing or non-search turn"]+=1
                elif any(r.get("overflowUpdates") or r.get("approximateBelief") for r in rows):
                    excluded["earlier compression"]+=1
                elif max(r["beliefPeak"] for r in rows)>MAX_POOL:
                    excluded["peak above exact audit limit"]+=1
                elif len(rows)<4:
                    excluded["no comparison turn"]+=1
                else:
                    last=len(rows)-1
                    candidates=range(max(0,last-8),last-2)
                    prior=min(candidates,key=lambda i:(abs(math.log(rows[i]["positions"]/rows[last]["positions"])),-i))
                    values=inspect(folder,side,rows,prior,exe)
                    game=dict(id=name,side=side,**values)
                    save(dest/(name+".json"),game)
                    valid.append(game)
            assert len(valid)+sum(excluded.values())==len(games)
            groups[arm]=dict(totalLosses=len(games),excluded=excluded,byColor=Counter(g["side"] for g in valid),
                             loss=describe(valid,"loss"),comparison=describe(valid,"comparison"))
    summary=dict(panels=groups,implementation=hash_file(Path(__file__)),nativeSource=pin,originalNative=hash_file(ORIGINAL),
                 protocol=hash_file(DESIGN),endings=hash_file(study/"terminal-clock-review.json"))
    save(dest/"result.json",summary)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    with compute_slot("Count exact hidden king threats across both colors of the completed clock comparison"):
        main()
