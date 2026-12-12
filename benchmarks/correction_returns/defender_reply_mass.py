"""Test a fixed private opponent model on the mass it assigns to fatal replies."""
from collections import defaultdict
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.concealed_threats import attacked, digest, difficulty, losing_replies
from benchmarks.opponent_portfolio.frozen_model_fidelity import opening, read_game, timestamp
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent

PLAN = ROOT / "benchmarks/plans/local-defender-reply-mass-2026-11-14.json"


def odds(p):
    assert 0 < p < 1
    return p / (1 - p)


def run_game(game, model, rates):
    board = FowBoard()
    frames = game["frames"]
    rows = []
    for ply, frame in enumerate(frames[:-1]):
        if ply and attacked(board, board.turn):
            count, losing = losing_replies(board)
            if 0 < len(losing) < count:
                side = "white" if board.turn else "black"
                view = frame[side]
                same = frames[ply-1][side] == view
                menu = sorted(m.uci() for m in fow_moves(board))
                probs = model.probabilities(view, menu, board.turn, ply)
                assert set(probs) == set(menu) and abs(sum(probs.values())-1) < 2e-6
                base = rates[difficulty(count, len(losing))]["byView"][same]
                mass = math.fsum(probs[m] for m in losing)
                adjusted = odds(base) * math.sqrt(odds(mass)/odds(len(losing)/count))
                forecast = adjusted/(1+adjusted)
                lost = frames[ply+1]["move"] in losing
                assert lost == (ply+2 == len(frames) and game["reason"]=="King capturable"
                                and game["result"]==("0-1" if board.turn else "1-0"))
                rows.append(dict(ply=ply, unchanged=same, legal=count, fatal=len(losing), actual=lost,
                                 base=base, corrected=forecast, mass=mass))
        board.push_uci(frames[ply+1]["move"])
    return rows


def main():
    with compute_slot("fixed private defender reply probability mass"):
        plan = read(PLAN)
        prior = read(ROOT/plan["priorStudy"])
        archive = read(ROOT/prior["data"])
        assert archive["bothTop20"] and archive["activeVersionsOnly"]
        by_id = {entry["id"]:entry for entry in archive["games"]}
        train = read(ROOT/plan["modelTrainingInventory"])["games"]
        previous = read(ROOT/plan["previousEvidence"]/"games.json")
        cutoff = max(map(timestamp, train))+1800
        used_ids = {e["id"] for e in [*train, *previous]}
        prefixes = {opening(read_game(entry)) for entry in train}
        prefixes.update(opening(read_game(by_id[g["id"]])) for g in previous)
        selected = []
        for entry in sorted(archive["games"], key=lambda e:digest("defender-reply-mass-01"+e["id"])):
            if entry["id"] in used_ids:
                continue
            game = read_game(entry)
            prefix = opening(game)
            if timestamp(game) <= cutoff or prefix in prefixes:
                continue
            prefixes.add(prefix)
            selected.append(entry)
            if len(selected) == 128:
                break
        out = ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"selection.json",selected)
        rates_path = ROOT/plan["previousEvidence"]/"prediction.json"
        rates = read(rates_path)["rateTable"]
        model = RolloutOpponent(ROOT/plan["model"])
        groups = defaultdict(list)
        sums = [0.,0.]
        trials = []
        for entry in selected:
            rows = run_game(read_game(entry), model, rates)
            key = "/".join(sorted([entry["whitePlayerId"],entry["blackPlayerId"]]))
            for row in rows:
                scores = [(row[p]-row["actual"])**2 for p in ("base","corrected")]
                groups[key].append(scores[1]-scores[0])
                for j,value in enumerate(scores):
                    sums[j] += value
            trials.append(dict(id=entry["id"], matchup=key, rows=rows))
        save(out/"trials.json",trials)
        sample = [(sum(values),len(values)) for values in groups.values()]
        n = sum(v[1] for v in sample)
        draws = []
        rng = random.Random(2111570251)
        if n:
            for _ in range(4000):
                picks = rng.choices(sample,k=len(sample))
                draws.append(sum(x for x,_ in picks)/sum(y for _,y in picks))
        interval = [sorted(draws)[i] for i in (99,3899)] if draws else [None,None]
        score = dict(games=len(selected), escapable=n, matchups=len(groups),
                     brier=[total/n for total in sums] if n else [], interval=interval,
                     passed=n>=48 and len(groups)>=12 and interval[1]<0,
                     sourcePins={str(p.relative_to(ROOT)):sha(p) for p in (PLAN,Path(__file__),rates_path,
                            ROOT/plan["model"], ROOT/plan["modelTrainingInventory"],ROOT/prior["data"],
                            out/"selection.json",out/"trials.json")})
        save(out/"score.json",score)
        print({k:v for k,v in score.items() if k!="sourcePins"})


if __name__=="__main__":
    main()
