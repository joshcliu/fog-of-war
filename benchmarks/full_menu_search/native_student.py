"""Qualify a private continuation player by distilling frozen native search."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import json
import random
import sys
import time

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
sys.path.append(str(ROOT / 'results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/runtime/site-packages'))
import chess
from benchmarks.branch_iteration.public_dynamics_corpus import opening
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.native_continuation_policy import SearchStudent, private_features
from research.private_action_returns import History


@dataclass
class Example:
    family: str
    board: np.ndarray
    phase: int
    menu: np.ndarray
    target: int
    values: np.ndarray
    ply: int


def archive_data(plan):
    folder = ROOT / plan["archive"]
    assert read(ROOT / plan["verifiedArchive"])["passed"]
    jobs = read(ROOT / plan["originalPlan"])["games"]
    already_seen = {c["originSeed"] for c in read(ROOT / plan["excludeOriginPlan"])["cases"].values()}
    openings = defaultdict(set)
    by_index = {}
    for job in jobs:
        game = folder / f"game-{job['index']:04d}"
        # Only opening moves are used to mark reserved families.
        transcript = {s: read(game / (s+"-private.json"))["ownMoves"] for s in ("white", "black")}
        first = [transcript[s][str(i)] for i, s in enumerate(["white","black"]*4) if str(i) in transcript[s]]
        family = opening(first)
        openings[job["split"]].add(family)
        by_index[job["index"]] = family
    drop = {"train": already_seen | openings["validation"] | openings["test"],
            "validation": already_seen | openings["test"]}
    panels = defaultdict(list)
    stats = Counter()
    pins = {}
    for job in jobs:
        split = job["split"]
        family = by_index[job["index"]]
        if split not in drop:
            continue
        if family in drop[split]:
            stats[split+"GamesExcludedOverlap"] += 1
            continue
        game = folder / f"game-{job['index']:04d}"
        finish = read(game / "result.json")
        assert finish["spec"] == job and not finish["censored"]
        eligible = []
        for side in ("white", "black"):
            path = game / (side+"-private.json")
            assert sha(path) == finish["files"][path.name]
            data = read(path)
            rpc = game / side / "private-rpc.jsonl"
            if not rpc.exists():
                assert not any(d["teacher"] for d in data["decisions"].values())
                continue
            pins[str(rpc.relative_to(ROOT))] = sha(rpc)
            teacher = {}
            with rpc.open() as wire:
                for line in wire:
                    packet = json.loads(line)
                    if packet["direction"] == "output" and "row" in packet["value"]:
                        rec = packet["value"]
                        teacher[rec["row"]["ply"]] = rec
            actor = History(side == "white")
            for ply, view in enumerate(data["observations"]):
                actor.observe(view)
                key = str(ply)
                if key not in data["ownMoves"]:
                    continue
                uci = data["ownMoves"][key]
                d = data["decisions"][key]
                if d["teacher"] and ply >= 8:
                    stats[split+"TeacherPositions"] += 1
                    rec = teacher[ply]
                    assert rec["move"] == uci == d["move"] and rec["observation"] == view
                    solver = rec["row"]
                    scan = solver.get("kingGuard") or {}
                    values = scan.get("values") or {}
                    if (solver["source"] in ("search", "search_checkpoint") and scan.get("completed")
                            and set(values) == set(d["legal"])):
                        legal = actor.tracker.legal_moves()
                        names = [m.uci() for m in legal]
                        assert set(names) == set(values)
                        targets = np.array([values[k] for k in names], dtype=np.float32)
                        assert np.isfinite(targets).all() and np.max(np.abs(targets)) < 1.001
                        board, phase, menu = private_features(actor, legal)
                        eligible.append(Example(family, board, phase, menu, names.index(uci), targets, ply))
                    else:
                        stats[split+"IncompleteOrOtherSource"] += 1
                actor.tracker.record_move(chess.Move.from_uci(uci))
        stats[split+"Games"] += 1
        rng = random.Random(f"{plan['seed']}/{job['index']}")
        panels[split].extend(rng.sample(eligible, min(24, len(eligible))))
    assert not {r.family for r in panels['train']} & {r.family for r in panels['validation']}
    return panels, dict(stats), pins


def batch(rows):
    width = max(len(r.menu) for r in rows)
    menu = np.zeros((len(rows), width, 3), dtype=np.int64)
    values = np.zeros((len(rows), width), dtype=np.float32)
    valid = np.zeros_like(values, dtype=bool)
    for i, r in enumerate(rows):
        n = len(r.menu)
        menu[i, :n], values[i, :n], valid[i, :n] = r.menu, r.values, True
    return (torch.from_numpy(np.stack([r.board for r in rows])).long(),
            torch.tensor([r.phase for r in rows]), torch.from_numpy(menu),
            torch.tensor([r.target for r in rows]), torch.from_numpy(values), torch.from_numpy(valid))


def fit(rows, mode, seed):
    torch.manual_seed(seed)
    network = SearchStudent()
    optimizer = torch.optim.AdamW(network.parameters(), lr=.001)
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[r.family].append(i)
    names = sorted(groups)
    rng = random.Random(seed)
    losses = []
    for _ in range(12):
        indices = [rng.choice(groups[rng.choice(names)]) for _ in rows]
        train_loss = []
        for start in range(0, len(rows), 48):
            obs, phase, menu, chosen, scores, valid = batch([rows[i] for i in indices[start:start+48]])
            logits, approx = network(obs, phase, menu)
            logp = logits.masked_fill(~valid, -1e9).log_softmax(-1)
            loss = F.nll_loss(logp, chosen)
            if mode == 'full':
                soft = (scores/.20).masked_fill(~valid, -1e9).softmax(-1)
                centered = scores - (scores*valid).sum(1, keepdim=True)/valid.sum(1, keepdim=True)
                value_loss = ((approx - centered).square()*valid).sum(1)/valid.sum(1)
                loss = loss - (soft*logp).sum(1).mean() + .25*value_loss.mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            train_loss.append(loss.item())
        losses.append(float(np.mean(train_loss)))
    return network.eval(), losses


@torch.inference_mode()
def assess(network, rows):
    groups = defaultdict(list)
    for start in range(0, len(rows), 48):
        part = rows[start:start+48]
        obs, phase, menu, chosen, scores, valid = batch(part)
        logits, _ = network(obs, phase, menu)
        logp = logits.masked_fill(~valid, -1e9).log_softmax(-1)
        for i, r in enumerate(part):
            order = logp[i, :len(r.menu)].argsort(descending=True).tolist()
            groups[r.family].append([float(r.target == order[0]), float(r.target in order[:3]),
                                     -float(logp[i, r.target]), float(max(r.values)-r.values[order[0]]), r.ply])
    grouped = {}
    for label, cutoff in (("all", 8), ("postOpening", 24)):
        grouped[label] = {g: np.mean([s[:4] for s in obs if s[4]>=cutoff], axis=0).tolist()
                          for g, obs in groups.items() if any(s[4]>=cutoff for s in obs)}
    torch.set_num_threads(1)
    latencies = {}
    for size in (1, 32):
        inputs = batch(rows[:size])[:3]
        for _ in range(4):
            network(*inputs)
        ticks = []
        for _ in range(40):
            started = time.perf_counter()
            network(*inputs)
            ticks.append((time.perf_counter()-started)/size)
        latencies[str(size)] = float(np.median(ticks))
    torch.set_num_threads(4)
    return grouped, latencies


def main(path):
    plan = read(path)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", plan)
    panels, stats, archives = archive_data(plan)
    pins = [path, Path(__file__), ROOT/'research/native_continuation_policy.py', ROOT/plan['originalPlan'],
            ROOT/plan['verifiedArchive'], ROOT/plan['excludeOriginPlan'], ROOT/'vendor/mit-starter/uniform_random.py',
            ROOT/'research/private_action_returns.py']
    save(out/"pins.json", {**archives, **{str(p.relative_to(ROOT)): sha(p) for p in pins}})
    counts = {k: dict(rows=len(v), menus=sum(len(r.menu) for r in v), families=len({r.family for r in v}))
              for k, v in panels.items()}
    save(out/"dataset.json", dict(counts=counts, coverage=stats))
    print(counts, flush=True)
    results, all_groups = {}, {}
    torch.set_num_threads(4)
    for mode in ("commit", "full"):
        net, loss = fit(panels['train'], mode, plan['seed'])
        actor = out / (mode+".pt")
        torch.save(net.state_dict(), actor)
        loaded = SearchStudent()
        loaded.load_state_dict(torch.load(actor, map_location="cpu", weights_only=True))
        loaded.eval()
        grouped, latency = assess(loaded, panels['validation'])
        all_groups[mode] = grouped
        results[mode] = {k: np.mean(list(v.values()), axis=0).tolist() for k, v in grouped.items()}
        results[mode].update(secondsPerBoard=latency, hash=sha(actor), epochLoss=loss)
        print(mode, results[mode]['all'], flush=True)
    order = ('top1','top3','NLL','valueGap')
    a, b = (np.array([all_groups[m]['all'][g] for g in sorted(all_groups[m]['all'])]) for m in ('commit','full'))
    rng = np.random.default_rng(plan['seed'])
    delta = b-a
    limits = np.quantile(delta[rng.integers(len(a),size=(8000,len(a)))].mean(axis=1), [.025,.975], axis=0)
    overall = delta.mean(axis=0)
    checks = dict(coverage=len(a)>=20 and len(panels['validation'])>=200,
                  top3=bool(overall[1]>0), lowerTeacherValueGap=bool(overall[3]<0), logloss=bool(overall[2]<=.05))
    save(out/'validation-families.json', all_groups)
    review = dict(results=results, metricOrder=order, fullMinusCommit95=dict(zip(order, limits.T.tolist())),
                  checks=checks, passed=all(checks.values()), strengthMeasured=False)
    save(out/'review.json', review)
    print(checks,flush=True)


if __name__ == "__main__":
    with compute_slot("distill whole-menu search into a batched private continuation player"):
        main(Path(sys.argv[1]).resolve())
