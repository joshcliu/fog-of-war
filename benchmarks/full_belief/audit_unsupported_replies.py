"""Identify which hidden piece or movement constraint excluded a recorded reply."""
from collections import Counter
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def audit():
    plan=read(ROOT/"benchmarks/plans/sketch5-opponent-memory-2026-11-18-v1.json")
    labels=read(ROOT/"results/local-opponent-memory-review-2026-11-18-v1.json")["labels"]
    folder=ROOT/plan["inputs"];out=ROOT/plan["output"];seal=read(out/"seal.json")
    initial=read(folder/"comparison.json")
    models={}
    for section in ("private","oracle"):
        forecast=out/(section+".json")
        assert sha(forecast)==seal["arms"][section]
        models[section]={a["id"]:a["replies"] for a in read(forecast) if a["mode"]=="cold"}
    totals=Counter(); missing=[]; added_loss=Counter(); per_case=Counter()
    for c in read(folder/"private.json"):
        key=c["id"]
        for j,uci in enumerate(c["actions"]):
            action=chess.Move.from_uci(uci)
            seen=Counter(r["reply"] for r in labels[key] if r["action"]==j and r["reply"])
            actual=FowBoard(initial[key]["fen"]);actual.push(action)
            boards=[FowBoard(fen) for fen in c["roots"]]
            for board in boards:board.push(action)
            alive=[b for b in boards if not outcome(b,Counter([position_key(b)]))]
            for reply,n in seen.items():
                parsed=chess.Move.from_uci(reply)
                assert parsed in fow_moves(actual)
                oracle=models["oracle"][key][j][reply]
                prior=models["private"][key][j].get(reply,0.)
                has=sum(parsed in fow_moves(b) for b in alive)
                assert bool(prior)==bool(has)
                kind="supported" if has else "unsupported"
                totals[kind]+=n
                per_case[key]+=n
                added_loss[kind]+=n*math.log(oracle/max(prior,1e-8))
                if has:continue
                role=actual.piece_at(parsed.from_square)
                sources=sum(b.piece_at(parsed.from_square)==role for b in alive)
                kind="all worlds ended" if not alive else ("matching piece absent from source" if not sources else "no legal route despite matching source")
                missing.append(dict(id=key,ply=c["ply"],side=c["side"],action=uci,reply=reply,occurrences=n,
                                    matchingPieces=sources,nonterminalWorlds=len(alive),roots=len(boards),actualPiece=role.symbol(),
                                    reason=kind, seenByFocal=c["views"][-1][parsed.from_square]!="?", oracleProbability=oracle))
    analysis=dict(counts=totals,misses=missing,caseCount=len(set(m["id"] for m in missing)),
                  uniqueOriginActionReply=len(missing),conditionalMeanLogLossGap={k:v/totals[k] for k,v in added_loss.items()},
                  shareOfPooledExcessLoss=added_loss["unsupported"]/sum(added_loss.values()),
                  provenance=sha(out/"seal.json"))
    save(ROOT/"results/local-opponent-memory-support-audit-2026-11-18-v1.json",analysis)
    print(analysis["counts"],analysis["caseCount"],analysis["uniqueOriginActionReply"],analysis["conditionalMeanLogLossGap"],analysis["shareOfPooledExcessLoss"])
    for v in sorted(missing,key=lambda v:-v["occurrences"])[:4]:print(v)


if __name__=="__main__":
    with compute_slot("audit missing replies using archived positions"):audit()
