"""Reconstruct private inputs and next-turn targets from the original move logs on CPU."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
import numpy as np
import torch

from benchmarks.branch_iteration.private_value_replay import encode
from benchmarks.branch_iteration.spatial_value_study import agreement, material
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.private_action_transition import network


def move_image(views, white, previous, action):
    move = chess.Move.from_uci(action)
    markers = np.zeros((4, 8, 8), dtype=np.uint8)
    for plane, square in enumerate((move.from_square, move.to_square)):
        markers[plane].flat[square if white else chess.square_mirror(square)] = 255
    if move.promotion:
        markers[2].fill({chess.KNIGHT: 64, chess.BISHOP: 128,
                         chess.ROOK: 192, chess.QUEEN: 255}[move.promotion])
    markers[3].fill(round(255 * chess.square_distance(move.from_square, move.to_square) / 7))
    return np.concatenate((encode(views, white, previous), markers))


def audit(protocol):
    folder = ROOT / protocol["output"]
    assert read(folder / "protocol.json") == protocol
    original = read(folder / "result.json")
    hashes = read(folder / "models.json")
    coefficients = np.asarray(read(folder / "material.json"))
    sealed = read(folder / "sealed-values.json")
    cases = read(ROOT / protocol["leaves"])
    images, references = [], []
    for case, data in cases.items():
        private = data["private"]
        moves = private["ownMoves"]
        previous = moves[max(moves, key=int)] if moves else None
        for action in data["actions"]:
            references.append((case, action))
            images.append(move_image(private["observations"], private["side"] == "white", previous, action))

    design = read(ROOT / protocol["designPlan"])
    validation = [row for row in design["games"] if row["split"] == "validation"]
    game_ranges, labels = [], []
    for row in validation:
        game = read(ROOT / row["path"])
        frames = game["frames"]
        start = len(images)
        for t in range(8, len(frames) - 1):
            white = t % 2 == 0
            side = "white" if white else "black"
            views = [frame[side] for frame in frames[:t + 1]]
            images.append(move_image(views, white, frames[t - 1]["move"], frames[t + 1]["move"]))
            points = .5 if game["result"] == "1/2-1/2" else float((game["result"] == "1-0") == white)
            labels.append(points)
        game_ranges.append((start, len(images)))

    inputs = np.stack(images)
    expected = np.clip(material(inputs) @ coefficients, 0, 1)
    next_values = np.zeros(len(inputs))
    for start, end in game_ranges:
        for i in range(start, end):
            next_values[i] = expected[i + 2] if i + 2 < end else labels[i - len(references)]

    forecast_error = 0.
    metric_error = 0.
    local_tables = {}
    for arm in ("identity", "terminal", "transition"):
        values = expected
        if arm != "identity":
            members = []
            for seed in protocol["seeds"]:
                key = f"{arm}-{seed}"
                path = folder / f"{key}.pt"
                assert sha(path) == hashes[key]
                model = network().eval()
                model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
                with torch.inference_mode():
                    prediction = np.concatenate([
                        model(batch.float() / 255.)[:, 0].numpy()
                        for batch in torch.from_numpy(inputs).split(256)
                    ])
                members.append(np.clip(expected + prediction, 0, 1))
            values = np.mean(members, axis=0)
        local_tables[arm] = {}
        for i, (case, action) in enumerate(references):
            local_tables[arm].setdefault(case, {})[action] = float(values[i])
            forecast_error = max(forecast_error, abs(values[i] - sealed[arm][case][action]))
        errors = [float(np.mean((values[start:end] - next_values[start:end]) ** 2))
                  for start, end in game_ranges]
        for cohort, reference in original["validation"][arm]["byCohort"].items():
            measured = np.mean([error for error, row in zip(errors, validation, strict=True)
                                if row["cohort"] == cohort])
            metric_error = max(metric_error, abs(measured - reference))
    assert agreement(sealed, protocol) == original["archive"]
    archive = read(ROOT / protocol["archivePlan"])
    changes = {arm: [] for arm in sealed}
    for case in archive["cases"].values():
        name, native = case["id"], case["policy"]["native"]
        for arm in sealed:
            gpu = sealed[arm][name]
            cpu = local_tables[arm][name]
            if arm == "identity":
                assert max(cpu.values()) - min(cpu.values()) < 1e-12
                cpu = dict.fromkeys(cpu, next(iter(cpu.values())))
            def choice(scores):
                return min(scores, key=lambda action: (-scores[action], action != native, action))
            if choice(cpu) != choice(gpu):
                changes[arm].append(name)
    assert metric_error < 2e-5
    return dict(checkpoints=len(hashes), archiveMoves=len(references), validationGames=len(validation),
                validationTurns=len(labels), maxMovePredictionError=float(forecast_error),
                maxCohortMSEError=float(metric_error), selectionsChangedOnCPU=changes,
                movePredictionsWithin2eMinus5=bool(forecast_error < 2e-5), source=sha(Path(__file__)))


if __name__ == "__main__":
    protocol = read(Path(sys.argv[1]))
    with compute_slot("independent private transition CPU replay"):
        torch.set_num_threads(2)
        result = audit(protocol)
        target = ROOT / protocol["output"] / "independent-replay.json"
        if target.exists():
            assert read(target) == result
        else:
            save(target, result)
        print(json.dumps(result))
