"""Estimate the opposing player's last sightings and test their effect inside rollouts."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import os
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.full_belief.rollout_budget import line
from benchmarks.full_belief.survival_actor import ConservativeSeat
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player, private_view, move_features

SQUARES = np.arange(64)
NEIGHBORS = np.array([[int(chess.square_distance(a,b) == 1) for b in SQUARES.tolist()]
                      for a in SQUARES.tolist()], dtype=np.uint8)
PHASES, AGES, DENSITIES, TOKENS = 4, 4, 4, 14


def memory_keys(focal_last, last_time, view, ply):
    age = np.minimum(AGES - 1, np.searchsorted([0, 2, 8], ply-last_time))
    nearby = np.minimum(DENSITIES - 1, (NEIGHBORS @ (view != 0).astype(np.uint8)) // 2)
    coarse = SQUARES * PHASES + min(ply // 24, PHASES - 1)
    middle = coarse * TOKENS + focal_last
    fine = (middle * AGES + age) * DENSITIES + nearby
    return coarse, middle, fine


def empty_counts():
    return [np.zeros((k, TOKENS), dtype=np.int64) for k in
            (64 * PHASES, 64 * PHASES * TOKENS, 64 * PHASES * TOKENS * AGES * DENSITIES)]


def fit_shard(files):
    counts = empty_counts()
    examples = 0
    for file in files:
        data = {side:read(ROOT/file/(name+"-private.json"))["observations"]
                for side,name in [(True,"white"),(False,"black")]}
        assert len(data[True]) == len(data[False])
        for opponent in [True, False]:
            labels = np.zeros(64, dtype=np.uint8)
            focal_last = labels.copy()
            last_time = np.full(64, -100)
            # All coordinates and piece tokens are from the prospective opponent's orientation.
            for ply in range(len(data[opponent])-1):
                their_view = private_view(data[opponent][ply], opponent)
                focal_view = private_view(data[not opponent][ply], opponent)
                labels = np.where(their_view, their_view, labels)
                focal_last = np.where(focal_view, focal_view, focal_last)
                last_time[focal_view != 0] = ply
                if ply < 8 or ply % 4:
                    continue
                hidden = their_view == 0
                keys = memory_keys(focal_last, last_time, their_view, ply)
                for count, key in zip(counts, keys):
                    np.add.at(count, (key[hidden], labels[hidden]), 1)
                examples += int(hidden.sum())
    return counts, examples


def train(files, workers):
    counts = empty_counts()
    examples = 0
    # Returning a dense set of counts from every game would dominate the fit.
    with ProcessPoolExecutor(min(workers, 12)) as pool:
        for shard, n in pool.map(fit_shard, [files[i::12] for i in range(12)]):
            for total, local in zip(counts, shard):
                total += local
            examples += n
    coarse, middle, fine = counts
    def smooth(raw, prior):
        combined = raw + 16. * prior
        return combined / combined.sum(axis=1, keepdims=True)
    first = smooth(coarse, np.full((1, TOKENS), 1/TOKENS))
    second = smooth(middle, np.repeat(first, TOKENS, axis=0))
    probs = smooth(fine, np.repeat(second, AGES*DENSITIES, axis=0))
    return probs.argmax(axis=1).astype(np.uint8), examples


def remembered(views, side):
    last = np.zeros(64, dtype=np.uint8)
    times = np.full(64, -100)
    for ply, text in enumerate(views):
        view = private_view(text, side)
        last = np.where(view, view, last)
        times[view != 0] = ply
    return last, times


def reply_distribution(model, root, seats, action, ply):
    board = root.copy(stack=False)
    assert action in fow_moves(board)
    board.push(action)
    if outcome(board, Counter([position_key(board)])):
        return {"terminal":1.}
    other = seats[board.turn].clone()
    other.see(observation(board, board.turn))
    menu = sorted(other.tracker.legal_moves(), key=chess.Move.uci)
    assert set(menu) == set(fow_moves(board))
    flip = 0 if board.turn else 56
    key = move_features(other.view,np.asarray([m.from_square^flip for m in menu]),
                        np.asarray([m.to_square^flip for m in menu]),
                        np.asarray([(m.promotion or 1)-1 for m in menu]))
    state = model.states(other.view, other.memory, True, ply+1)[0]
    scores = model.policy(state, key).astype(float)
    weights = np.exp(scores - scores.max())
    return dict(zip([m.uci() for m in menu], (weights/weights.sum()).tolist()))


def run_case(task):
    case, mode, oracle, seed, pairs = task
    started = time.perf_counter()
    focal_side = case["side"] == "white"
    other_side = not focal_side
    focal = ConservativeSeat(focal_side)
    for view in case["views"]:
        focal.see(view)
    common = None
    if mode == "estimate":
        common = remembered(case["views"],other_side)
    elif mode == "exact":
        assert oracle
        common = remembered(case["opposingViews"], other_side)[0]
    roots = case["roots"]
    cache = {}
    memory_counts = None
    scores = np.zeros(2)
    end_counts = np.zeros((2,3), dtype=int)
    actions = [chess.Move.from_uci(v) for v in case["actions"]]
    rng = random.Random(seed + case["seed"])
    order = []
    timely = completed = 0
    for i in range(pairs):
        if not order:
            order = list(range(len(roots)))
            rng.shuffle(order)
        index = order.pop()
        fen = case["actualFen"] if oracle else roots[index]
        if fen not in cache:
            board = FowBoard(fen)
            assert board.turn == focal_side and observation(board,focal_side) == case["views"][-1]
            other = ConservativeSeat(other_side, board.castling_rights & board.occupied_co[other_side])
            other.see(observation(board,other_side))
            if mode == "exact":
                other.memory = common.copy()
            if mode == "estimate":
                key = memory_keys(*common, other.view, case["ply"])[-1]
                other.memory = np.where(other.view, other.view, TABLE[key])
            cache[fen] = board, {focal_side:focal, other_side:other}
        board,seats = cache[fen]
        shared_seed = rng.getrandbits(64)
        for j in ([1,0] if i%2 else [0,1]):
            val, length, end = line(MODEL,board,seats,actions[j],case["ply"],6,shared_seed,float("inf"))
            scores[j] += val
            if end:
                end_counts[j] += np.array([length<=2,length<=4,length<=6])
        elapsed = time.perf_counter()-started
        if elapsed <= .395:
            completed = i+1
            timely = int(scores[1]-scores[0] > .03*completed)
    distributions = []
    for action in actions:
        sums = defaultdict(float)
        chosen = [case["actualFen"]] if oracle else roots
        for fen, weight in Counter(chosen).items():
            board,seats = cache[fen]
            for move,p in reply_distribution(MODEL,board,seats,action,case["ply"]).items():
                sums[move] += p*weight/len(chosen)
        assert abs(sum(sums.values())-1) < 1e-7
        distributions.append(dict(sums))
    if oracle and mode == "estimate":
        other = seats[other_side]
        labels = remembered(case["opposingViews"], other_side)[0]
        hidden = other.view == 0
        memory_counts = [int(np.count_nonzero(m)) for m in
                         (hidden, hidden & (labels==other.memory), hidden & (labels>=2),
                          hidden & (labels>=2) & (labels==other.memory), hidden & (labels==0))]
    return dict(id=case["id"], mode=mode, oracle=oracle, completed=completed, move=timely,
                fixedMove=int(scores[1]-scores[0]>.03*pairs), score=(scores/pairs).tolist(),
                endCounts=end_counts.tolist(), replies=distributions, pairs=pairs, elapsed=elapsed,
                memoryAudit=memory_counts)


def initialize(model, table):
    global MODEL, TABLE
    MODEL = Player(model)
    TABLE = table


def run(path):
    plan=read(path)
    options=plan["method"]
    folder=ROOT/plan["inputs"]
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        try:
            assert all(sha(ROOT/f)==v for f,v in {**plan["hashes"], **plan["remoteHashes"]}.items())
            cpus = sorted(os.sched_getaffinity(0))
            workers = min(32,len(cpus))
            save(out/"hardware.json",dict(cpus=cpus,workers=workers,gpus=0,load=os.getloadavg()))
            train_files = read(folder/"training.json")
            table, labels = train(train_files,workers)
            save(out/"last-sighting-model.json",dict(table=table.tolist(),games=len(train_files),squareLabels=labels))
            private = read(folder/"private.json")
            with ProcessPoolExecutor(workers, initializer=initialize, initargs=(ROOT/options["model"],table)) as pool:
                seals = {}
                for arm in ["private","oracle"]:
                    cases=private
                    oracle=arm=="oracle"
                    if oracle:
                        assert sha(out/"private.json")==seals["private"]
                        control=read(folder/"comparison.json")
                        cases=[dict(r,actualFen=control[r["id"]]["fen"],opposingViews=control[r["id"]]["views"]) for r in cases]
                    tasks=[(r,mode,oracle,options["seed"],options["pairs"]) for r in cases
                           for mode in (["cold","estimate","exact"] if oracle else ["cold","estimate"])]
                    random.Random(options["seed"]).shuffle(tasks)
                    outputs=list(pool.map(run_case,tasks))
                    save(out/(arm+".json"),outputs)
                    seals[arm]=sha(out/(arm+".json"))
                    print(arm,len(outputs),seals[arm],flush=True)
            save(out/"seal.json",dict(arms=seals,plan=sha(path),model=sha(out/"last-sighting-model.json")))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__": run(Path(sys.argv[1]))
