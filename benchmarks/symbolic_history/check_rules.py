"""Check private transitions and action certificates around rare Fog of War moves."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, make_frame
from benchmarks.symbolic_history.audit import library, forecast, adjudicate
from benchmarks.submission_composition.study import save


def run(binary):
    cases = {
        "white en passant":"e2e4 a7a6 e4e5 d7d5 e5d6",
        "black en passant":"a2a3 d7d5 a3a4 d5d4 e2e4 d4e3",
        "both short castles":"g1f3 g8f6 g2g3 g7g6 f1g2 f8g7 e1g1 e8g8",
        "both long castles":"d2d4 d7d5 b1c3 b8c6 c1f4 c8f5 d1d2 d8d7 e1c1 e8c8",
    }
    for promotion in "qrbn":
        cases["both promotions "+promotion]="a2a4 h7h5 a4a5 h5h4 a5a6 h4h3 a6b7 h3g2 b7a8"+promotion+" g2h1"+promotion
    lib=library(binary)
    rows=[]
    for name, line in cases.items():
        board=FowBoard()
        frames=[make_frame(board,[180.,180.])]
        for uci in line.split():
            assert uci in {m.uci() for m in fow_moves(board)},(name,uci)
            board.push_uci(uci)
            frames.append(make_frame(board,[180.,180.],uci))
        for color in ("white","black"):
            own={i:frames[i+1]["move"] for i in range(int(color=="black"),len(frames)-1,2)}
            layouts,decisions,_=forecast(lib,color=="white",[f[color] for f in frames],own,{i:"fixture" for i in own})
            report=adjudicate(dict(side=color,game=name,seed=0),frames,layouts,decisions)
            rows.append(dict(case=name,side=color,**report["counts"]))
    return dict(fixtures=len(cases),perspectives=len(rows),checkedActions=sum(r["legalActions"] for r in rows),cases=rows)


if __name__=="__main__":
    report=run(Path(sys.argv[1]).resolve())
    save(Path(sys.argv[2]),report)
    print(report["fixtures"],report["perspectives"],report["checkedActions"])
