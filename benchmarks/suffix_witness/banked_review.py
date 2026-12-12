"""Join sealed private recovery outputs to the referee board solely to audit threat coverage."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation


def main(folder):
    plan=read(folder/"protocol.json")
    results=read(folder/"result.json")
    assert plan==read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    roster=dict(discovery="sketch5-submission-composition-2026-11-13-v1",
                replication="sketch5-public-shortlist-origins-2026-11-14-v1")
    records=[]
    totals={"short":Counter(),"burst":Counter()}
    for case,summary in zip(plan["cases"],results["cases"],strict=True):
        name=case["id"]
        assert name==summary["case"] and summary["seconds"]<=summary["cap"]
        seal=read(folder/name/"sealed.json")
        source=ROOT/"results"/roster[case["cohort"]]/name.removeprefix(case["cohort"]+"-")/"game/replay.json"
        assert sha(source)==plan["remoteHashes"][str(source.relative_to(ROOT))]
        frames=read(source)["frames"]
        data=read(ROOT/case["private"])
        white=data["side"]=="white"
        ply=summary["ply"]
        truth=FowBoard()
        for f in frames[1:ply+1]: truth.push_uci(f["move"])
        assert observation(truth,white)==data["observations"][-1]
        menu={m.uci():m for m in fow_moves(truth)}
        true_risk={}
        for move,uci in menu.items():
            truth.push(uci);true_risk[move]=truth.is_attacked_by(not white,truth.king(white));truth.pop()
        entry=dict(case=name,ownMove=frames[ply+1]["move"],arms={})
        for a in ("short","burst"):
            witnesses=seal[a]
            fens=[w[0] for w in witnesses]
            assert len(set(fens))==len(fens)==summary[a]["worlds"]
            if not fens:continue
            counts=Counter()
            for fen in fens:
                b=FowBoard(fen)
                assert observation(b,white)==data["observations"][-1] and {m.uci() for m in fow_moves(b)}==set(menu)
                for k,m in menu.items():
                    b.push(m);counts[k]+=b.is_attacked_by(not white,b.king(white));b.pop()
            # All moves in a tie are retained; this never uses the true board to pick a move.
            best=min(counts.values());tied=[k for k in menu if counts[k]==best]
            info=dict(placement=any(FowBoard(f).board_fen()==truth.board_fen() for f in fens),
                      truePlacementCount=sum(FowBoard(f).board_fen()==truth.board_fen() for f in fens),
                      chosenDanger=true_risk[entry["ownMove"]],dangerSeen=bool(counts[entry["ownMove"]]),
                      riskMinimizers=len(tied),safeFractionAmongTies=sum(not true_risk[k] for k in tied)/len(tied))
            totals[a].update(rescues=1,truePlacement=info["placement"],dangerousHistoricalMoves=info["chosenDanger"],
                             historicalDangersSeen=info["chosenDanger"] and info["dangerSeen"])
            entry["arms"][a]=info
        records.append(entry)
    save(folder/"posthoc-quality.json",dict(totals=totals,positions=records,scope="referee-only diagnostics after sealing"))
    print(totals)

if __name__=="__main__":
    with compute_slot("verify the recovered sets against privately hidden positions"):
        main(Path(sys.argv[1]))
