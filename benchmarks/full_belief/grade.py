"""Postgame grading for sealed full collections and alternative search draws."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.forecast import CAPTURE_ID, ID
from benchmarks.full_belief.menus import reference
from benchmarks.submission_composition.study import read,save,sha

ARMS=("uniform32","uniform128","tactical32","full")


def paired(rows, key, left, right):
    grouped=defaultdict(list)
    for r in rows:
        a,b=r["scores"][left][key],r["scores"][right][key]
        if a is not None and b is not None:
            grouped[r["seed"]].append(a-b)
    if not grouped:
        return None
    sizes=np.array([len(v) for v in grouped.values()])
    sums=np.array([sum(v) for v in grouped.values()])
    draw=np.random.default_rng(45111815).integers(len(sums),size=(20000,len(sums)))
    return dict(gain=float(sums.sum()/sizes.sum()),interval=np.quantile(sums[draw].sum(1)/sizes[draw].sum(1),
                [.025,.975]).tolist(),families=len(sums),rows=int(sizes.sum()))


def summarize(rows):
    if not rows:
        return {"positions":0}
    metrics={}
    for arm in ARMS:
        data=[r["scores"][arm] for r in rows]
        metrics[arm]=dict(placement=sum(r["truth"][arm] for r in rows))
        for key in ("kingHits","kingPos","recapHits","recapPos","kingFalse","kingNeg","recapFalse","recapNeg",
                    "playedKingHit","playedKingPos","anyKingMiss","anyRecapMiss","anyKingThreat"):
            metrics[arm][key]=sum(v[key] for v in data)
        for key in ("joint","king","recap"):
            vals=[v[key] for v in data if v[key] is not None]
            metrics[arm][key]=float(np.mean(vals)) if vals else None
    times=[r["ms"] for r in rows if r["n"]>32]
    return dict(positions=len(rows),families=len({r["seed"] for r in rows}),metrics=metrics,
                improvement=paired(rows,"joint","uniform32","tactical32"),
                kingImprovement=paired(rows,"king","uniform32","tactical32"),
                fullImprovement=paired(rows,"joint","uniform32","full"),
                p95MsAbove32=float(np.quantile(times,.95)) if times else None,
                nAbove32=len(times), timingCases=len(times),
                fullPresent32Missing=sum(r["truth"]["full"] and not r["truth"]["uniform32"] for r in rows),
                missingEvenFull=sum(not r["truth"]["full"] for r in rows))


def grade():
    upstream=ROOT/"results"/CAPTURE_ID
    calculated=ROOT/"results"/ID
    previous=read(upstream/"protocol.json")
    contract=read(calculated/"protocol.json")
    assert sha(ROOT/f"benchmarks/plans/{ID}.json")==sha(calculated/"protocol.json")
    assert all(sha(ROOT/p)==v for p,v in {**contract["hashes"],**contract["remoteHashes"],**previous["remoteHashes"]}.items())
    receipt=read(calculated/"receipt.json")
    assert receipt["binary"]==sha(calculated/"menus.so") and receipt["protocol"]==sha(calculated/"protocol.json")
    original=read(upstream/"receipt.json")
    rows=[];drop=Counter()
    for case in previous["cases"]:
        name=case["id"]
        sealed=calculated/(name+".json")
        assert sha(sealed)==receipt["results"][sealed.name]
        captured=upstream/name/"capture.json"
        assert sha(captured)==original["captures"][name+"/capture.json"]
        snaps={r["ply"]:r for r in read(captured)}
        values={r["ply"]:r for r in read(sealed)}
        assert set(values)==set(snaps)==set(case["anchors"])
        drop["phase not reached"]+=2-len(snaps)
        board=FowBoard()
        game=ROOT/case["game"]
        frames=read(game/"replay.json")["frames"]
        log={r["ply"]:r for r in map(json.loads,(game/"candidate.jsonl").read_text().splitlines())}
        for ply,f in enumerate(frames):
            if ply:
                board.push_uci(f["move"])
            if ply not in values:
                continue
            r=values[ply]; s=snaps[ply]
            if r["status"]!="sealed":
                drop[r["status"]]+=1
                continue
            true_layout=board.board_fen()
            moves=r["moves"]
            official={m.uci() for m in fow_moves(board)}
            if set(moves)!=official:
                drop["private/official menu disagreement"]+=1
            label=np.array(reference(board,moves))
            eligible=(label!=16)&(label!=8)
            if not eligible.any():
                drop["no graded move"]+=1
                continue
            mask_file=upstream/name/s["pool"]
            assert sha(mask_file)==s["sha256"]
            with gzip.open(mask_file,"rt") as file:
                indices={i for i,fen in enumerate(file) if fen.partition(" ")[0].replace("~","")==true_layout}
            truth={key:bool(indices.intersection(draw)) for key,draw in r["extractions"].items()}
            truth["full"]=bool(indices)
            truth["live"]=any(fen.partition(" ")[0].replace("~","")==true_layout for fen in log[ply]["roots"])
            scores={}
            for arm,fc in r["forecasts"].items():
                counts={int(k):np.array(v) for k,v in fc["counts"].items()}
                # Common denominator for every arm, including zero-probability hidden threats.
                # Any difference in legality across snapshots is separately reported.
                king_y=(label&1)!=0
                recap_y=(label&2)!=0
                can_recap=(label&4)!=0
                kp=counts[1]/fc["n"];rp=counts[2]/fc["n"]
                king_score=float(np.mean((kp[eligible]-king_y[eligible])**2))
                recap=float(np.mean((rp[can_recap]-recap_y[can_recap])**2)) if can_recap.any() else None
                joint=.5*(king_score+float(np.mean((rp[eligible]-recap_y[eligible])**2)))
                kos=king_y&eligible; caps=recap_y&eligible
                played=moves.index(log[ply]["move"]) if log[ply]["move"] in moves else None
                scores[arm]=dict(joint=joint,king=king_score,recap=recap,kingPos=int(kos.sum()),
                    kingHits=int((kos&(kp>0)).sum()),recapPos=int(caps.sum()),recapHits=int((caps&(rp>0)).sum()),
                    kingFalse=int((eligible&~king_y&(kp>0)).sum()),kingNeg=int((eligible&~king_y).sum()),
                    recapFalse=int((can_recap&~recap_y&(rp>0)).sum()),recapNeg=int((can_recap&~recap_y).sum()),
                    anyKingMiss=bool((kos&(kp==0)).any()),anyRecapMiss=bool((caps&(rp==0)).any()),
                    anyKingThreat=bool(kos.any()),playedKingPos=bool(played is not None and kos[played]),
                    playedKingHit=bool(played is not None and kos[played] and kp[played]>0),
                    anyInvalidPrediction=bool(counts[16].any()))
            rows.append(dict(id=name,seed=case["seed"],opponent=case["opponent"],game=case["game"],side=case["color"],
                             ply=ply,ms=r["featuresAndNativeDrawMs"],n=r["size"],matched=r["matched"],
                             nMoves=len(moves),coverage=s["traceCoverage"],truth=truth,scores=scores,
                             checked=r["checkedRefereeMoves"],played=log[ply]["move"]))
    matched=[r for r in rows if r["matched"]]
    primary=summarize(matched)
    gain=primary.get("improvement")
    passed=bool(gain and gain["families"]>=16 and gain["interval"][0]>0 and primary["kingImprovement"]["gain"]>=0
                and primary["p95MsAbove32"] is not None and primary["p95MsAbove32"]<=150
                and not drop["private/official menu disagreement"]
                and not any(r["scores"]["full"]["anyInvalidPrediction"] for r in matched))
    report=dict(captures=original["completed"],matched=primary,reconstructed=summarize([r for r in rows if not r["matched"]]),
                attrition=dict(drop),passed=passed,checked=sum(r["checked"] for r in rows),cases=rows,
                sealed=sha(calculated/"receipt.json"),grader=sha(Path(__file__)))
    dest=ROOT/"results/local-full-belief-tactical-coverage-2026-11-18-v1-review.json"
    if dest.exists():
        assert read(dest)==report
    else:
        save(dest,report)
    print(json.dumps(dict(matched=len(matched),total=len(rows),passed=passed,attrition=dict(drop),primary=primary)))


if __name__=="__main__":
    with compute_slot("grade sealed full-belief tactical predictions against independent referee"):
        grade()
