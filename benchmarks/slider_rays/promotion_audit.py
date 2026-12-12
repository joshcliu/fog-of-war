"""Compare hidden promotion actions and native branch coverage after closed games."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,observation
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot


def examples():
    source=ROOT/"results/sketch5-slider-rays-origins-2026-11-14-rc1"
    records=[]
    for spec in read(source/"protocol.json")["games"]:
        if spec["stage"]!="population":
            continue
        folder=source/spec["id"]/"game"
        frames=read(folder/"replay.json")["frames"]
        side=spec["color"]=="white"
        telemetry={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        b=FowBoard()
        for frame,nxt in zip(frames,frames[1:]):
            m=chess.Move.from_uci(nxt["move"])
            enemy=b.turn!=side
            b.push(m)
            if not enemy or not m.promotion or nxt[spec["color"]][m.to_square]!="?":
                continue
            row=telemetry.get(nxt["ply"])
            if not row:
                continue
            roots=[FowBoard(fen) for fen in row["roots"]]
            target=m.to_square
            kind=chess.piece_symbol(m.promotion)
            counts=Counter()
            for root in roots:
                assert root.turn==side and observation(root,side)==nxt[spec["color"]]
                piece=root.piece_at(target)
                if piece is not None and piece.color!=side:
                    counts[piece.symbol().lower()]+=1
                else:
                    counts["other"]+=1
            promoted=sum(counts[k] for k in "qrbn")
            records.append(dict(game=spec["id"],op=spec["opponent"],ply=nxt["ply"],square=chess.square_name(target),
                truth=kind,source=row["source"],worlds=row["currentWorlds"],roots=len(roots),counts=dict(counts),
                truthSquareRepresented=counts[kind]>0,conditionalQueenFraction=counts["q"]/promoted if promoted else None))
    return records


def public():
    folder=ROOT/"data/public-top20-2026-11-13-v3"
    manifest=read(folder/"manifest.json")
    partition=read(ROOT/"results/sketch5-slider-rays-2026-11-14-rc1/partition.json")
    training={r["id"] for r in partition if r["split"]=="training"}
    events=Counter()
    for r in manifest["games"]:
        if r["id"] not in training:
            continue
        path=ROOT/r["path"]
        assert sha(path)==r["sha256"]
        frames=read(path)["frames"]
        for f in frames[1:]:
            if len(f["move"])!=5:
                continue
            seat="black" if f["ply"]%2==1 else "white"
            sq=chess.parse_square(f["move"][2:4])
            if f[seat][sq]=="?":
                events[f["move"][-1]]+=1
    return dict(distinctGames=len(training),destinationUnseenPromotions=events)


if __name__=="__main__":
    with compute_slot("audit hidden promotion choices and representation in search roots"):
        records=examples()
        data=dict(publicTraining=public(),prospectiveGames=48,hiddenSuccessors=len(records),
                  withSearchRoots=sum(r["roots"]>0 for r in records),
                  represented=sum(r["truthSquareRepresented"] for r in records),records=records)
        save(ROOT/"results/private-slider-rays-rc1/hidden-promotions.json",data)
        print(json.dumps({k:v for k,v in data.items() if k!="records"}))
