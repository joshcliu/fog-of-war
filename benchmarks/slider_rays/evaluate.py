"""Evaluate frozen recommendations on private decision logs with referee-only labels."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.slider_rays.data import digest
from benchmarks.slider_rays.features import PrivateMemory, truth_labels
from benchmarks.slider_rays.policy import Predictor, shortlist, select
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot

DESIGN = ROOT/"benchmarks/plans/private-slider-rays-rc1.json"
TRAINED = ROOT/"results/sketch5-slider-rays-2026-11-14-rc1"
OUT = ROOT/"results/private-slider-rays-rc1"
MODES = ("current", "history")


def extract(job):
    study, game = job
    folder = ROOT/"results"/study/game["id"]/"game"
    assert read(folder/"audit.json")["passed"]
    summary = read(folder/"summary.json")
    assert summary["failure"] is None and all(summary[k] == v for k,v in game.items())
    frames = read(folder/"replay.json")["frames"]
    events = list(map(json.loads, (folder/"candidate.jsonl").read_text().splitlines()))
    records = {r["ply"]: r for r in events}
    board = FowBoard()
    counts = Counter({position_key(board):1})
    memory = PrivateMemory(game["color"] == "white")
    rows, packed, squares = [], [], []
    sequence = [frame["move"] for frame in frames[1:]]
    for ply, (frame, played) in enumerate(zip(frames, sequence)):
        memory.observe(frame[game["color"]])
        if board.turn == memory.white:
            row = records.pop(ply)
            assert row["move"] == played and memory.view == observation(board, board.turn)
            moves = shortlist(row)
            if moves:
                guard = row["kingGuard"]
                samples = [memory.encode(m) for m in moves]
                for x, loc in samples:
                    packed.append(x)
                    squares.append(loc)
                raw = [guard["counts"][m][1]/guard["worlds"] for m in moves]
                values = [guard["values"][m] for m in moves]
                assert set(moves) <= {m.uci() for m in fow_moves(board)}
                labels = []
                for move in moves:
                    board.push_uci(move)
                    labels.append(truth_labels(board, memory.white))
                    board.pop()
                if labels[0][0]:
                    assert ply == len(frames)-2 and summary["score"] == 0 and summary["reason"] == "King capturable"
                rows.append((ply,moves,np.array(raw),values,np.stack(labels)))
        board.push_uci(played)
        counts[position_key(board)] += 1
    assert not records and rows and outcome(board,counts) == (summary["result"],summary["reason"])
    return dict(id=game["id"],study=study,seed=game["seed"],color=game["color"],op=game["opponent"],
                trajectory=digest(sequence),trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"),
                rows=rows,packed=np.stack(packed),squares=np.stack(squares))


def load_games(studies, models, excluded):
    jobs = [(study,game) for study in studies for game in read(ROOT/"results"/study/"protocol.json")["games"]
            if game["stage"] == "population"]
    with ProcessPoolExecutor(max_workers=6) as pool:
        games = list(pool.map(extract, jobs, chunksize=2))
    assert not {g["trajectory"] for g in games} & excluded, "Identical full game crosses evaluation boundary"
    families = defaultdict(list)
    for g in games:
        families[(g["study"],g["op"],g["seed"])].append(g["color"])
    assert all(sorted(colors)==["black","white"] for colors in families.values())
    for g in games:
        x, locations = g.pop("packed"), g.pop("squares")
        preds = {m:models[m](x,locations) for m in MODES}
        offset = 0
        for i, row in enumerate(g["rows"]):
            size = len(row[1])
            g["rows"][i] = (*row,{m:v[offset:offset+size] for m,v in preds.items()})
            offset += size
        assert offset == len(x)
    return games


def fit(games, mode):
    numerator = denominator = 0.
    for g in games:
        for _, _, raw, _, labels, preds in g["rows"]:
            delta = preds[mode][:,0].astype(float) - raw
            numerator += np.mean(delta * (labels[:,0] - raw))/len(g["rows"])
            denominator += np.mean(delta**2)/len(g["rows"])
    return float(np.clip(numerator/denominator,0,1)) if denominator else 0.


def evaluate(games, mix):
    details, comparisons = [], []
    for g in games:
        brier, slider_brier, rescues, harms, switches, ray_error = (Counter() for _ in range(6))
        slider_count = 0
        examples = []
        for ply, moves, raw, values, labels, preds in g["rows"]:
            y = labels[:,0].astype(int)
            slider = labels[:,1:9].any(axis=1)
            slider_count += int(slider.sum())
            probs = {m:raw + mix[m]*(p[:,0] - raw) for m,p in preds.items()}
            for m,p in preds.items():
                ray_error[m] += float(np.square(p[:,1:9] - labels[:,1:9]).mean())
            for m,p in dict(native=raw, **probs).items():
                losses = (p-y)**2
                brier[m] += float(losses.mean())/len(g["rows"])
                slider_brier[m] += float(losses[slider].sum())
                i = select(moves,values,raw,p)
                if i:
                    switches[m] += 1
                    gain = int(y[0]-y[i])
                    rescues[m] += gain>0
                    harms[m] += gain<0
                    if m=="history" and gain:
                        examples.append(dict(ply=ply,release=moves[0],alternate=moves[i],
                                             native=[raw[0],raw[i]],history=[p[0],p[i]],gain=gain))
        d = {k:v for k,v in g.items() if k!="rows"}
        d.update(brier=brier,switches=switches,rescues=rescues,harms=harms,examples=examples,
                 sliderLabels=slider_count,sliderLoss=slider_brier,turns=len(g["rows"]),
                 actions=sum(len(row[1]) for row in g["rows"]),rayLoss=ray_error)
        details.append(d)
    total = {}
    for m in ("native", *MODES):
        total[m] = dict(brier=float(np.mean([g["brier"][m] for g in details])),
                        switches=sum(g["switches"][m] for g in details),
                        gamesChanged=sum(g["switches"][m]>0 for g in details),
                        rescues=sum(g["rescues"][m] for g in details),harms=sum(g["harms"][m] for g in details),
                        sliderPositiveBrier=sum(g["sliderLoss"][m] for g in details)/max(1,sum(g["sliderLabels"] for g in details)))
        if m in MODES:
            total[m]["meanDirectionalBrier"] = float(np.mean([g["rayLoss"][m]/g["turns"] for g in details]))
    opponents = {}
    for op in sorted({g["op"] for g in details}):
        sample = [g for g in details if g["op"]==op]
        opponents[op] = {m:dict(rescues=sum(g["rescues"][m] for g in sample),
                                harms=sum(g["harms"][m] for g in sample)) for m in ("native",*MODES)}
    rng = np.random.default_rng(114701002)
    groups = defaultdict(lambda:defaultdict(list))
    for g in details:
        groups[(g["study"],g["op"])][g["seed"]].append([g["brier"][m]-g["brier"]["history"] for m in ("native","current")])
    for pairs in groups.values():
        values = np.array([np.mean(pair,axis=0) for pair in pairs.values()])
        comparisons.append(values[rng.integers(len(values),size=(5000,len(values)))].sum(axis=1))
    ci = np.quantile(sum(comparisons)/(len(details)/2),[.025,.975],axis=0).T.tolist()
    hist = total["history"]
    gates = dict(beatNative=hist["brier"]<total["native"]["brier"],beatCurrent=hist["brier"]<total["current"]["brier"],
                 changedFour=hist["gamesChanged"]>=4,positiveNet=hist["rescues"]>hist["harms"],
                 opponentsClean=all(v["history"]["rescues"]>=v["history"]["harms"] for v in opponents.values()))
    return dict(games=len(details),turns=sum(g["turns"] for g in details),actions=sum(g["actions"] for g in details),
                sliderPositiveActions=sum(g["sliderLabels"] for g in details),models=total,opponents=opponents,
                pairedBrierGainIntervals=dict(native=ci[0],current=ci[1]),gates=gates,diagnosticPass=all(gates.values()),
                records=details)


def main():
    design = read(DESIGN)
    provenance = read(TRAINED/"training.json")
    assert provenance["completed"] and provenance["partition"] == sha(TRAINED/"partition.json")
    assert provenance["plan"] == sha(ROOT/"benchmarks/plans"/(TRAINED.name+".json"))
    models, parity = {}, {}
    for mode in MODES:
        npz = TRAINED/(mode+".npz")
        assert sha(npz) == provenance["runs"][mode]["weights"]
        models[mode] = Predictor(npz,mode=="history")
        check = TRAINED/(mode+"-parity.npz")
        assert sha(check)==provenance["runs"][mode]["parity"]
        with np.load(check, allow_pickle=False) as pairs:
            result = models[mode](pairs["packed"],pairs["squares"])
            parity[mode] = float(np.max(np.abs(result-pairs["predicted"])))
            assert parity[mode] < .0001, parity
    public = {r["trajectory"] for r in read(TRAINED/"partition.json")}
    cal_file = OUT/"calibration.json"
    if not cal_file.exists():
        calibrated = load_games(design["calibration"],models,public)
        assert len(calibrated)==144
        mix = {m:fit(calibrated,m) for m in MODES}
        save(cal_file,dict(coefficients=mix,parity=parity,models={m:provenance["runs"][m]["weights"] for m in MODES},
                           records=[{k:g[k] for k in ("study","id","trajectory","trace","replay")} for g in calibrated]))
    calibration = read(cal_file)
    assert calibration["parity"]==parity and calibration["models"]=={m:provenance["runs"][m]["weights"] for m in MODES}
    mix = calibration["coefficients"]
    fit_trajectories = {g["trajectory"] for g in calibration["records"]}
    games = load_games(design["historicalAudit"],models,public)
    assert len(games)==120
    result = evaluate(games,mix)
    repeated = [g for g in games if g["trajectory"] in fit_trajectories]
    repeated_pairs = {(g["study"],g["op"],g["seed"]) for g in repeated}
    clean = evaluate([g for g in games if (g["study"],g["op"],g["seed"]) not in repeated_pairs],mix)
    clean.pop("records")
    result["calibrationOverlap"] = [g["id"] for g in repeated]
    result["disjointPairsSensitivity"] = clean
    result["advance"] = result["diagnosticPass"] and clean["diagnosticPass"]
    result.update(calibration=sha(cal_file),design=sha(DESIGN),code=sha(Path(__file__)),
                  policy=sha(Path(__file__).with_name("policy.py")))
    save(OUT/"historical-audit.json", result)
    print(json.dumps({k:v for k,v in result.items() if k!="records"},indent=2))


if __name__ == "__main__":
    with compute_slot("private slider-ray checkpoint portability and game-history action audit"):
        main()
