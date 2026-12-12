"""Compare sampled contingent plans with equal numbers of simulated opponent decisions."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, position_key
from uniform_random import ObservationTracker
from reference.evaluator import Stockfish
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha
from research.observation_planner import Simulator, compatible_boards, evaluate, fit, legal, terminal


def run_case(spec, plan):
    folder = ROOT / spec["directory"]
    out = ROOT / plan["output"] / spec["id"]
    out.mkdir()
    seed = spec["simulationSeed"]
    side, ply = spec["white"], spec["ply"]
    color = "white" if side else "black"
    frames = read(folder / "replay.json")["frames"]
    if ply >= len(frames)-1:
        return dict(spec=spec,status="game-ended")
    tracker = ObservationTracker(side)
    for i in range(ply + 1):
        tracker.observe(frames[i][color])
        if i < ply and i % 2 == int(not side):
            tracker.record_move(chess.Move.from_uci(frames[i+1]["move"]))
    menu = tuple(sorted(m.uci() for m in tracker.legal_moves()))
    rows = [json.loads(line) for line in (folder / "opponent.jsonl").read_text().splitlines()]
    row, = [r for r in rows if r["ply"] == ply]
    if row["source"] != "search" or row.get("error") or not row.get("roots"):
        return dict(spec=spec,status="no-search-roots")
    boards, excluded = compatible_boards(row["roots"],tracker.current,side,menu)
    if len(boards) < 8:
        return dict(spec=spec,status="insufficient-distinct-roots",distinct=len(boards),excluded=excluded)
    rng = random.Random(seed)
    rng.shuffle(boards)
    train,holdout = boards[:4],boards[4:12]
    probes = [rng.random() for _ in train]
    held_quantiles = [[rng.random(),rng.random()] for _ in holdout]
    truth_quantiles = [rng.random() for _ in range(8)]
    engine = Stockfish(ROOT / plan["engine"])
    try:
        # A new UCI game per uncached query prevents earlier arms influencing the Stockfish hash table.
        analyse = engine.engine.analyse
        def independent(board,*args,**kwargs):
            return analyse(board,*args,game=object(),**kwargs)
        engine.engine.analyse = independent
        sim = Simulator(RolloutOpponent(ROOT / plan["model"]),engine,ply)
        def train_plan(positions):
            samples = [{action:sim.observe_reply(b,action,q) for action in menu}
                       for b,q in zip(positions,probes,strict=True)]
            return fit(samples)
        single,one_choices,one_values = train_plan([train[0]]*4)
        diverse,many_choices,many_values = train_plan(train)
        native = row["move"]
        assert native in menu
        # Seal both complete private policies before examining the physical test position.
        selections = {"one":(single,one_choices[single]),"diverse":(diverse,many_choices[diverse]),
                      "native":(native,many_choices[native])}
        private = dict(actions={k:a for k,(a,_) in selections.items()},menu=menu, roots=[b.fen(en_passant="fen") for b in train],
                       heldoutRoots=len(holdout), priorsUsed="current-private-view", equalRootSimulations=4*len(menu),
                       oneValues=one_values,diverseValues=many_values,
                       continuations={k:[[list(v),a] for v,a in sorted(mapping.items())] for k,(_,mapping) in selections.items()})
        save(out/"private-plan.json",private)
        def score_boards(cases):
            table = {a:[sim.observe_reply(board,a,q,reps) for board,q,reps in cases]
                     for a in sorted({a for a,_ in selections.values()})}
            return {k:evaluate(a,mapping,table[a]) for k,(a,mapping) in selections.items()}
        validation = score_boards([(b,q,None) for b,qq in zip(holdout,held_quantiles,strict=True) for q in qq])
        actual = FowBoard()
        repetitions = Counter({position_key(actual):1})
        for frame in frames[1:ply+1]:
            actual.push_uci(frame["move"])
            repetitions[position_key(actual)] += 1
        assert terminal(actual,side,repetitions) is None and legal(actual)==menu
        truth = score_boards([(actual,q,repetitions) for q in truth_quantiles])
        def unsafe(a):
            after=actual.copy(stack=False);after.push_uci(a)
            return after.is_attacked_by(not side,after.king(side))
        return dict(spec=spec,status="complete",distinct=len(boards),excluded=excluded,actions=private["actions"],
                    validated=validation,actual=truth,exposed={k:unsafe(a) for k,(a,_) in selections.items()},
                    rootSimulationsPerArm=4*len(menu),leafCalls=engine.calls)
    finally:
        engine.close()


def review(rows):
    import numpy as np
    scores = {}
    changes = 0
    chances = []
    panels = sorted({r["spec"]["panel"] for r in rows})
    for panel in panels:
        cases = [r for r in rows if r["status"]=="complete" and r["spec"]["panel"]==panel]
        card = {"eligible":len(cases)}
        for kind in ("validated","actual"):
            card[kind] = {arm:sum(r[kind][arm]["value"] for r in cases)/len(cases) if cases else None
                          for arm in ("one","diverse","native")}
        card["exposures"] = {arm:sum(r["exposed"][arm] for r in cases) for arm in ("one","diverse","native")}
        changes += sum(r["actions"]["one"]!=r["actions"]["diverse"] for r in cases)
        for seed in sorted({r["spec"]["seed"] for r in cases}):
            block=[r for r in cases if r["spec"]["seed"]==seed]
            chances.append([r["validated"]["diverse"]["value"]-r["validated"]["one"]["value"] for r in block])
        scores[panel]=card
    interval = None
    if chances:
        rng=np.random.default_rng(133490111)
        idx=rng.integers(0,len(chances),size=(10000,len(chances)))
        sums=np.array([sum(c) for c in chances]);counts=np.array([len(c) for c in chances])
        interval=np.quantile(sums[idx].sum(1)/counts[idx].sum(1),[.025,.975]).tolist()
    success=bool(interval and interval[0]>0 and sum(p["eligible"] for p in scores.values())>=12
                 and all(p["eligible"]>=5 and p["validated"]["diverse"]>p["validated"]["one"]
                         and p["actual"]["diverse"]>=p["actual"]["one"]
                         and p["exposures"]["diverse"]<=p["exposures"]["native"] for p in scores.values()))
    return dict(statuses=Counter(r["status"] for r in rows),panels=scores,choiceChanges=changes,
                pairedHeldout95=interval,qualifiedForTerminalGames=success)


def main(path):
    plan=read(path)
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"];out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        for name,digest in plan["hashes"].items():
            assert sha(ROOT/name)==digest,name
        with ProcessPoolExecutor(max_workers=plan["workers"]) as pool:
            rows=list(pool.map(partial(run_case,plan=plan),plan["cases"]))
        save(out/"cases.json",rows);save(out/"result.json",review(rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    main(parser.parse_args().plan)
