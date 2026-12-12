"""Fit a shared value-of-computation network from paired search continuations."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from benchmarks.v6_search_allocation.scorer import ARMS, FEATURES, vector


def training_rows(origins, held_out):
    rows, labels = [], []
    seen = set()
    for origin in origins:
        opening = origin["opening"]
        if not opening or opening in seen or opening in held_out:
            raise ValueError("Missing, duplicated or held-out training opening")
        seen.add(opening)
        repeats = origin["repeats"]
        if not repeats or len({r["stream"] for r in repeats}) != len(repeats):
            raise ValueError("Missing or repeated paired stream")
        for r in repeats:
            if any(r[a] not in (0, .5, 1) for a in ("native", *ARMS)):
                raise ValueError("Invalid terminal points")
        for arm in ARMS:
            rows.append(vector(origin["features"][arm]))
            labels.append(np.mean([r[arm] - r["native"] for r in repeats]))
    if len(seen) < 2:
        raise ValueError("Need two or more independent training openings")
    return np.asarray(rows, dtype=np.float32), np.asarray(labels, dtype=np.float32)


def fit(origins, held_out, *, seed, device, epochs=160):
    x, y = training_rows(origins, held_out)
    mean = x.mean(axis=0, dtype=np.float64)
    scale = x.std(axis=0, dtype=np.float64)
    scale[scale < 1e-6] = 1.
    inputs = torch.as_tensor((x - mean) / scale, device=device, dtype=torch.float32)
    target = torch.as_tensor(y, device=device)
    torch.manual_seed(seed)
    net = nn.Sequential(nn.Linear(len(FEATURES), 32), nn.ReLU(), nn.Linear(32, 32),
                        nn.ReLU(), nn.Linear(32, 1)).to(device)
    optimizer = torch.optim.AdamW(net.parameters(), lr=.003, weight_decay=.01)
    for _ in range(epochs):
        optimizer.zero_grad()
        loss = (net(inputs).flatten() - target).square().mean()
        loss.backward()
        optimizer.step()
    net = net.cpu().eval()
    return net, mean, scale


def predict(model, features):
    net, mean, scale = model
    x = (np.stack([vector(row) for row in features]) - mean) / scale
    with torch.inference_mode():
        return net(torch.as_tensor(x, dtype=torch.float32)).flatten().numpy()


def export(path, model, margin=0.):
    if not np.isfinite(margin) or margin < 0:
        raise ValueError("Invalid allocation margin")
    net, mean, scale = model
    arrays = []
    for i in (0, 2, 4):
        weights = net[i].weight.detach().numpy().astype(float)
        bias = net[i].bias.detach().numpy().astype(float)
        if i == 0:
            weights /= scale
            bias -= weights @ mean
        arrays.extend((weights.ravel(), bias))
    values = np.concatenate(arrays)
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite model coefficients")
    with Path(path).open("x") as output:
        print("fogitos-allocation-mlp-v1", format(margin, ".17g"), file=output)
        print(*(format(v, ".17g") for v in values), file=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training", type=Path, help="JSON array of independent paired training origins")
    parser.add_argument("reserved", type=Path, help="JSON array of disjoint reserved opening identifiers")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    parser.add_argument("--margin", type=float, required=True)
    args = parser.parse_args()
    training = json.loads(args.training.read_text())
    reserved = set(json.loads(args.reserved.read_text()))
    if not reserved:
        raise ValueError("Declare independent reserved openings")
    export(args.output, fit(training, reserved, seed=args.seed, device=args.device), args.margin)
