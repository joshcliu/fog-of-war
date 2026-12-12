"""Measure full-history training resets against an exact short-window sampler on fresh games."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from math import exp
from pathlib import Path
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.reset_corpus import rank
from benchmarks.submission_composition.study import read,save,sha
from research.conditional_hidden_history import PrivateTrainingGame
from research.private_history_resets import enumerate_histories, legal_menu


def select(plan):
    held = read(ROOT/plan["excludeShort"])
    for path in plan["exclude"]:
        held.extend(dict(opening=c["opening"],seed=c["originSeed"]) for c in read(ROOT/path)["cases"].values())
    openings = {r["opening"] for r in held}
    seeds = {r["seed"] for r in held}
    rows = []
    games = read(ROOT/plan["manifest"])["games"]["test"]
    for g in sorted(games,key=lambda x:rank("full-history",x["path"])):
        opening = sha256(" ".join(g["opening"]).encode()).hexdigest()
        if opening in openings or g["seed"] in seeds or g["failure"]:
            continue
        path = (ROOT/g["path"]).with_name("replay.json")
        assert sha(path) == g["replayHash"]
        replay = read(path)
        assert replay["timeControl"] == {"baseSeconds":180.,"incrementSeconds":2.}
        plies = [i for i in range(24,min(81,len(replay["frames"])-1)) if (i%2==0) == (g["side"]=="white")]
        if not plies:
            continue
        rows.append(dict(ply=min(plies,key=lambda i:rank("full-history",g["path"],i)),
                    path=str(path.relative_to(ROOT)),side=g["side"],opening=opening,seed=g["seed"],replayHash=g["replayHash"]))
        seeds.add(g["seed"])
        openings.add(opening)
        if len(rows) == 24:
            break
    return rows


def review_path(frames, example, moves):
    """Validate reconstructed referee and both seats from move one."""
    side = example["side"]
    actual, board = FowBoard(), FowBoard()
    counts = Counter({position_key(board):1})
    transcripts = {n:dict(observations=[],ownMoves={}) for n in ("white","black")}
    for i in range(len(moves)+1):
        for name, record in transcripts.items():
            record["observations"].append(observation(board,name=="white"))
        assert transcripts[side]["observations"][-1] == frames[i][side]
        assert outcome(board,counts) is None
        if board.turn == (side=="white"):
            assert legal_menu(actual) == legal_menu(board)
        if i == len(moves):
            return dict(moves=moves, endpoint=board.fen(en_passant="fen",promoted=True),
                        privateDigest=rank(transcripts[side],frames[i]["clocks"][int(side=="black")]),
                        enemyDigest=rank(transcripts["black" if side=="white" else "white"]))
        move = moves[i]
        seat = "white" if board.turn else "black"
        if seat == side:
            assert move == frames[i+1]["move"]
        assert move in legal_menu(board)
        transcripts[seat]["ownMoves"][str(i)] = move
        actual.push_uci(frames[i+1]["move"])
        board.push_uci(move)
        counts[position_key(board)] += 1


def run(example):
    start = time.monotonic()
    frames = read(ROOT/example["path"])["frames"]
    game = PrivateTrainingGame(frames,example["ply"],example["side"])
    short,_ = enumerate_histories(frames,example["ply"],example["side"])
    for offset in (0,2):
        # Conditional probabilities must agree with exhaustive three-ply path masses
        # when the other enemy move is fixed.
        pos = len(game.actions)-3+offset
        fixed = 2-offset
        enumeration = {b["moves"][offset]:b["weight"] for b in short
                       if b["moves"][fixed] == game.actions[-3+fixed]}
        alternatives = game.conditional(game.actions,pos)
        weights = {m:exp(v) for m,v,_ in alternatives}
        assert enumeration.keys()==weights.keys()
        assert all(abs(enumeration[m]/sum(enumeration.values())-weights[m]/sum(weights.values()))<1e-10 for m in weights)
    rng = random.Random(rank("short",example["path"]))
    baseline = rng.choices(short,weights=[b["weight"] for b in short],k=64)
    baseline_seconds = time.monotonic()-start
    selected, samples, changes, chain_updates = [], [], [], []
    for chain in (0,1):
        paths, fens, changed = game.sample(random.Random(rank(chain,example["path"])),2)
        indices = [round(i*(len(paths)-1)/31) for i in range(32)]
        selected.extend(paths[i] for i in indices)
        samples.extend(fens[i] for i in indices)
        changes.append(changed)
        chain_updates.append(len(paths))
    original = review_path(frames,example,game.actions)
    earlier = [i for i,p in enumerate(selected) if p[:-3] != game.actions[:-3]]
    distinct = [i for i,p in enumerate(selected) if p != game.actions]
    picked = (earlier or distinct or [0])[0]
    witness = review_path(frames,example,selected[picked])
    assert witness["privateDigest"] == original["privateDigest"] and witness["endpoint"] == samples[picked]
    if distinct:
        assert witness["enemyDigest"] != original["enemyDigest"]
    return dict(**example, shortBoards=len({b["fen"] for b in baseline}), fullBoards=len(set(samples)),
                shortSupport=len({b["fen"] for b in short}), fullPaths=len(set(selected)), earlier=bool(earlier),
                chainUpdates=chain_updates, changed=changes, original=original, witness=witness,
                samples=[dict(moves=p,board=f) for p,f in zip(selected,samples,strict=True)],
                totalSeconds=time.monotonic()-start, baselineAndOracleSeconds=baseline_seconds)


def main():
    design = ROOT/"benchmarks/plans/private-history-gibbs-training-2026-11-16-v1.json"
    plan = read(design)
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    origins = select(plan)
    save(out/"origins.json",origins)
    if len(origins)<16:
        save(out/"qualification.json",dict(qualifiedForTraining=False,reason="coverage",origins=len(origins)))
        return
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(run,origins))
    files = {}
    for i,r in enumerate(rows):
        f = out/f"origin-{i:03d}.json"
        save(f,r)
        files[f.name] = sha(f)
    short = sum(r["shortBoards"]>=8 for r in rows)
    full = sum(r["fullBoards"]>=8 for r in rows)
    earlier = sum(r["earlier"] for r in rows)
    report = dict(origins=len(rows),earlier=earlier,shortEight=short,fullEight=full,
                  medianShort=statistics.median(r["shortBoards"] for r in rows),
                  medianFull=statistics.median(r["fullBoards"] for r in rows),
                  medianSeconds=statistics.median(r["totalSeconds"] for r in rows),
                  uniqueOpenings=len({r["opening"] for r in rows}),uniqueSeeds=len({r["seed"] for r in rows}),
                  qualifiedForTraining=bool(earlier*2>=len(rows) and full>short),files=files,
                  protocol=sha(design),generator=sha(ROOT/"research/conditional_hidden_history.py"),
                  exhaustiveControl=sha(ROOT/"research/private_history_resets.py"),runner=sha(Path(__file__)))
    save(out/"qualification.json",report)
    print({k:v for k,v in report.items() if k!="files"},flush=True)


if __name__ == "__main__":
    with compute_slot("qualify whole-history private training resets"):
        main()
