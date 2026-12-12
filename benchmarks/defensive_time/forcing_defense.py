"""Does a comparably safe defense buy a tempo by forcing the opponent to answer?"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import isfinite
from pathlib import Path
import sys
import json

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def pressure(fen, move):
    b=FowBoard(fen)
    actor=b.turn
    b.push_uci(move)
    enemy=b.king(not actor)
    if (enemy is None or b.is_attacked_by(not actor,b.king(actor))
            or not b.is_attacked_by(actor,enemy)):
        return False
    replies=fow_moves(b)
    if len(replies)<6:
        return False
    escapes=0
    for r in replies:
        b.push(r)
        escapes+=not b.is_attacked_by(actor,b.king(not actor))
        b.pop()
        if escapes>2:
            return False
    return True


def examine(folder, side):
    offers=[]
    count=Counter()
    rows=map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())
    frames=read(folder/"replay.json")["frames"]
    for row in rows:
        native=row["move"]
        g=row.get("kingGuard") or {}
        if not g.get("completed") or row["source"] not in ("search","search_checkpoint"):
            continue
        n=g["worlds"]
        assert (row["ply"],row["digest"])==(g["endpoint"],g["digest"])
        if (not n or g["counts"].get(native,[0])[0]!=n or not g["counts"][native][1]
                or not 4<=len(row["roots"])<=32 or not g["values"]):
            continue
        count["warningsWithRoots"]+=1
        values=g["values"]
        high=max(v for v in values.values() if isfinite(v))
        legal=[a for a,v in values.items() if isfinite(v) and high-v<=.2 and g["counts"][a][0]==n]
        if native not in legal:
            legal.append(native)
        danger={a:g["counts"][a][1] for a in legal}
        simple=min(legal,key=lambda a:(danger[a],a!=native,-values.get(a,float("-inf")),a))
        if danger[simple]>=danger[native]:
            continue
        options=[a for a in legal if danger[a]<danger[native] and danger[a]-danger[simple]<=.02*n]
        if len(options)<2:
            continue
        count["multipleDefenses"]+=1
        view=frames[row["ply"]][side]
        roots=row["roots"]
        assert all(observation(FowBoard(fen),side=="white")==view for fen in roots)
        fractions={a:sum(pressure(fen,a) for fen in roots)/len(roots) for a in options}
        alt=min(options,key=lambda a:(-fractions[a],danger[a],a!=simple,-values.get(a,float("-inf")),a))
        if fractions[alt]>=.5 and fractions[alt]-fractions[simple]>=.25:
            offers.append(dict(ply=row["ply"],native=native,defense=simple,alternative=alt,worlds=len(roots),
                               rates={a:fractions[a] for a in (simple,alt)},
                               risk={a:[danger[a],n] for a in (native,simple,alt)}))
    return dict(game=folder.parent.name,counts=count,offers=offers)


def worker(task):
    return examine(*task)


def main(path):
    plan=read(path)
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        for k,v in plan["hashes"].items():
            assert sha(ROOT/k)==v,k
        tasks=[]
        for cohort in plan["cohorts"]:
            folder=ROOT/"results"/cohort
            for g in read(folder/"protocol.json")["games"]:
                if g["stage"]=="population":
                    tasks.append((folder/g["id"]/"game",g["color"]))
        with ProcessPoolExecutor(max_workers=4) as pool:
            records=list(pool.map(worker,tasks))
        save(out/"private.json",records)
        counts=Counter()
        examples=[]
        families=set()
        for (folder,side),r in zip(tasks,records,strict=True):
            counts.update(r["counts"])
            if not r["offers"]:
                continue
            table={c["ply"]:c for c in r["offers"]}
            b=FowBoard()
            frames=read(folder/"replay.json")["frames"]
            for ply,frame in enumerate(frames[:-1]):
                if ply in table:
                    x=table[ply]
                    assert b.turn==(side=="white") and observation(b,b.turn)==frame[side]
                    fen=b.fen(en_passant="fen")
                    simple,alt=(pressure(fen,x[n]) for n in ("defense","alternative"))
                    counts["switches"]+=1
                    counts["improvedForcingPosition"]+=int(alt and not simple)
                    counts["lostForcingPosition"]+=int(simple and not alt)
                    families.add((folder.parents[1].name,r["game"].rsplit("-",1)[0]))
                    examples.append(dict(game=r["game"],fen=fen,originalPressure=simple,alternatePressure=alt,**x))
                b.push_uci(frames[ply+1]["move"])
        save(out/"result.json",dict(games=len(tasks),counts=counts,examples=examples,distinctFamilies=len(families),
                                    worthBranches=len(families)>=6 and counts["improvedForcingPosition"]>=.75*counts["switches"]))
        print(dict(counts),len(families))


if __name__=="__main__":
    main(Path(sys.argv[1]))
