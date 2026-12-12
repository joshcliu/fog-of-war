"""Does logged private support contain the actual next two views after the move Fogitos played?"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.observation_planner import compatible_boards
from uniform_random import ObservationTracker


def inspect(folder):
    game=read(folder/"replay.json")
    assert not game.get("failedSide") and "release" in (game["white"],game["black"])
    side=game["white"]=="release"
    who="white" if side else "black"
    rows={r["ply"]:r for r in (json.loads(line) for line in (folder/"opponent.jsonl").read_text().splitlines())}
    frames=game["frames"]
    checkpoints=[n+int(not side) for n in (8,24,40,56,72)]
    tracker=ObservationTracker(side)
    actual=FowBoard()
    counts=Counter({position_key(actual):1})
    by_ply={}
    for ply,f in enumerate(frames[:max(checkpoints)+1]):
        assert observation(actual,side)==f[who]
        tracker.observe(f[who])
        if ply in checkpoints:
            if ply+3>=len(frames):
                by_ply[ply]=dict(status="no-next-decision")
            else:
                row=rows[ply]
                assert row["move"]==frames[ply+1]["move"] and outcome(actual,counts) is None
                if row["source"]!="search" or row.get("error") or not row.get("roots"):
                    by_ply[ply]=dict(status="no-eligible-search",source=row["source"])
                else:
                    menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
                    boards,excluded=compatible_boards(row["roots"], f[who],side,menu)
                    # Fix the ordering before examining either future view.
                    seed=int.from_bytes(sha256(f"{folder.parent.name}:{folder.parents[1].name}:{ply}".encode()).digest()[:8],"big")
                    random.Random(seed).shuffle(boards)
                    first=chess.Move.from_uci(row["move"])
                    target1,target2=frames[ply+1][who],frames[ply+2][who]
                    reference=actual.copy(stack=False)
                    reference.push(first)
                    assert observation(reference,side)==target1
                    reference.push_uci(frames[ply+2]["move"])
                    assert observation(reference,side)==target2 and frames[ply+2]["ply"]==ply+2
                    values=[]
                    for b in boards:
                        true_placement=b.board_fen()==actual.board_fen()
                        after=b.copy(stack=False)
                        after.push(first)
                        reps=Counter({position_key(b):1})
                        reps[position_key(after)]+=1
                        own_seen=observation(after,side)==target1 and outcome(after,reps) is None
                        both=False
                        if own_seen:
                            for m in fow_moves(after):
                                child=after.copy(stack=False)
                                child.push(m)
                                if observation(child,side)==target2:
                                    ledger=reps.copy()
                                    ledger[position_key(child)]+=1
                                    if outcome(child,ledger) is None:
                                        both=True
                                        break
                        values.append((true_placement,own_seen,both))
                    def metrics(n):
                        s=values[:n]
                        return dict(placement=any(v[0] for v in s),ownView=any(v[1] for v in s),
                                    nextDecision=any(v[2] for v in s))
                    by_ply[ply]=dict(status="checked", boards=len(boards),retained=row.get("currentWorlds"),excluded=excluded,
                                    rootMove=row["move"], observedResponse=frames[ply+2]["move"],
                                    one=metrics(1),four=metrics(4),all=metrics(len(boards)))
        if ply+1<len(frames):
            move=chess.Move.from_uci(frames[ply+1]["move"])
            if actual.turn==side:
                tracker.record_move(move)
            actual.push(move)
            counts[position_key(actual)]+=1
    return [dict(folder=str(folder.relative_to(ROOT)),ply=ply,
                **by_ply.get(ply,dict(status="no-next-decision"))) for ply in checkpoints]


def main():
    out=ROOT/"results/local-private-predictive-coverage-2026-11-15-v1"
    cohorts=["sketch5-paired-rollouts-2026-11-14-rc1","sketch5-paired-rollouts-2026-11-14-rc2",
             "sketch5-before-fog-opening-2026-11-14-rc1","sketch5-ranked-hidden-attacks-2026-11-15-v1"]
    with compute_slot("post-game observable support coverage"):
        out.mkdir(exist_ok=False)
        folders=[path for cohort in cohorts for path in sorted((ROOT/"results"/cohort).glob("population-release-*/game"))]
        assert len(folders)==96
        save(out/"design.json",dict(cohorts=cohorts,source=sha(Path(__file__)),expectedGames=96,
            plies=[8,24,40,56,72],detail="Add 1 for Black, require genuine subsequent decision. One, four and all distinct compatible logged roots are nested in a case-deterministic shuffle, keeping all when fewer. Test actual placement and the two next observed private views after the recorded own move against every legal reply. Sampled roots lack historical repetition counts. Treat coverage as an upper bound on support, independent of probability or action quality. Historical analysis only.",
            hashes={str(f.relative_to(ROOT)):sha(f) for d in folders for f in (d/"replay.json",d/"opponent.jsonl")}))
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows=[r for case in pool.map(inspect,folders) for r in case]
        groups=defaultdict(list)
        for r in rows:
            groups[r["ply"]//2*2].append(r)
        table={}
        for ply,cases in sorted(groups.items()):
            counts=Counter(r["status"] for r in cases)
            checked=[r for r in cases if r["status"]=="checked"]
            table[ply]=dict(counts=dict(counts),**{arm:{field:sum(r[arm][field] for r in checked)
                   for field in ("placement","ownView","nextDecision")} for arm in ("one","four","all")},
                   unexplainedDespiteNonempty=sum(r["boards"]>0 and not r["all"]["nextDecision"] for r in checked))
        save(out/"cases.json",rows)
        save(out/"result.json",table)
        print(json.dumps(table))


if __name__=="__main__":
    main()
