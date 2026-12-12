"""Postgame audit of what each independent sample says about immediately losing moves."""
from collections import Counter
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,fow_moves,observation


def inspect(p,root,c):
    board,_,_,private=position(p,c)
    side=board.turn
    view=private[c["side"]]["observations"][-1]
    moves=sorted(fow_moves(board),key=lambda m:m.uci())
    actual={m.uci() for m in moves if danger(board,m,side)}
    choices=read(root/f"query-{c['index']:03d}/decisions.json")
    samples=[]; matrices={}; truth=set()
    for repeat in (0,1):
        row=choices[f"live-{repeat}"]
        if row["source"]!="search" or row["worlds"]==0:
            return dict(index=c["index"],eligible=False,source=row["source"])
        roots=Counter(row["roots"])
        samples.append(roots)
        for fen in roots.keys()-matrices.keys():
            b=FowBoard(fen)
            assert b.turn==side and observation(b,side)==view and set(fow_moves(b))==set(moves)
            matrices[fen]={m.uci() for m in moves if danger(b,m,side)}
            if b.board_fen()==board.board_fen(): truth.add(fen)
    warned=[set().union(*(matrices[fen] for fen in sample)) for sample in samples]
    union=warned[0]|warned[1]
    twin=samples[0]==samples[1]
    selected={k:v["move"] for k,v in choices.items()}
    first_pair=[selected[k] for k in ("live-0","tactical-0")]
    return dict(index=c["index"],eligible=True,side=c["side"],ply=c["ply"],game=c["originGame"],folder=c["sourceFolder"],
                worlds=[choices[f"live-{r}"]["worlds"] for r in (0,1)],
                rootOverlap=(samples[0]&samples[1]).total()/(samples[0]|samples[1]).total(),identicalRoots=twin,
                truePlacement=[bool(truth & s.keys()) for s in samples],
                menu=len(moves),actualExposure=sorted(actual),warned=[sorted(s) for s in warned],
                falseNegatives=[len(actual-s) for s in (*warned,union)],falsePositives=[len(s-actual) for s in (*warned,union)],
                chosen=selected,unsafeChosen={k:v in actual for k,v in selected.items()},
                saferFirstExpert=("live" if first_pair[0] not in actual else "tactical") if sum(m in actual for m in first_pair)==1 else None)


if __name__=="__main__":
    path=Path(sys.argv[1]);p=read(path);root=ROOT/p["output"]
    with compute_slot("postgame check of two private samples against the referee position"):
        assert read(root/"independent-query-review.json")["queries"]==4*len(p["cases"])
        rows=[inspect(p,root,c) for c in p["cases"].values()]
        ok=[r for r in rows if r["eligible"]]
        matrices={}
        for cls in (True,False):
            subset=[r for r in ok if r["identicalRoots"]==cls]
            matrices[str(cls)]=dict(positions=len(subset),acrossSeedChanges={
                e:sum(r["chosen"][e+"-0"]!=r["chosen"][e+"-1"] for r in subset) for e in ("live","tactical")})
        report=dict(positions=len(ok),moves=sum(r["menu"] for r in ok),immediateExposures=sum(len(r["actualExposure"]) for r in ok),
                    falseNegatives=[sum(r["falseNegatives"][i] for r in ok) for i in range(3)],
                    falsePositives=[sum(r["falsePositives"][i] for r in ok) for i in range(3)],
                    representedTruePlacements=[sum(r["truePlacement"][i] for r in ok) for i in range(2)],
                    representedByEither=sum(any(r["truePlacement"]) for r in ok),
                    medianRootOverlap=median(r["rootOverlap"] for r in ok),rootOverlapAndChoice=matrices,
                    directlySaferFirstChoice=Counter(r["saferFirstExpert"] or "equal" for r in ok),
                    immediateExposuresOfChosen={k:sum(r["unsafeChosen"][k] for r in ok) for k in ("live-0","tactical-0","live-1","tactical-1")},
                    code=sha(Path(__file__)),cases=rows)
        target=root/"root-coverage-review.json"
        if target.exists():assert read(target)==report
        else:save(target,report)
        print({k:v for k,v in report.items() if k!="cases"})
