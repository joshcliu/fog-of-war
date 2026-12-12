"""Postgame teacher-forcing diagnostic for the 70 previously sealed follow-up forecasts."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.followup_rollout import is_other_capture, quantify, forecast
from benchmarks.exchange_choice.register_followup import ID
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player, private_view, move_features


def observed_policy(frames, side, ply, model):
    """A native seat's full wire observations and own moves, up to its next decision."""
    actor = "white" if side else "black"
    tracker = ObservationTracker(side)
    for i, frame in enumerate(frames[:ply+1]):
        if i and (i % 2 == 1) == side:
            tracker.record_move(chess.Move.from_uci(frame["move"]))
        tracker.observe(frame[actor])
    menu = sorted(tracker.legal_moves(), key=chess.Move.uci)
    tokens = private_view(frames[ply][actor], side)
    state = model.states(tokens, np.zeros_like(tokens), True, ply)[0]
    flip = 0 if side else 56
    features = move_features(tokens,np.array([m.from_square^flip for m in menu]),
        np.array([m.to_square^flip for m in menu]),np.array([(m.promotion or 1)-1 for m in menu]))
    logits = model.policy(state,features).astype(float)
    weights = np.exp(logits-logits.max())
    return menu, weights/weights.sum()


def audit():
    archive = ROOT/"results"/ID
    plan = read(archive/"protocol.json")
    grade_file = ROOT/"results"/(ID.replace("sketch5-","local-")+"-review.json")
    grade = read(grade_file)
    assert grade["seal"]["forecasts"] == sha(archive/"forecasts.json")
    specs = {c["id"]:c for c in plan["cases"]}
    model = Player(ROOT/plan["model"])
    rows = []
    for c in grade["transferCases"]:
        s = specs[c["id"]]
        row = dict(id=c["id"], seed=c["seed"], label=c["label"], forecast=c["prediction"], prior=c["prior"],
                   reached=0., hasCapture=False)
        if c["status"]=="live":
            frames = read(ROOT/s["replay"])["frames"]
            ply = SEALED[c["id"]]["ply"]+2
            side = ply%2==0
            menu, probabilities = observed_policy(frames, side, ply, model)
            # Only after assigning probabilities, classify each legal action on the referee trajectory.
            board = FowBoard()
            for frame in frames[1:ply]:
                board.push_uci(frame["move"])
            reply = chess.Move.from_uci(frames[ply]["move"])
            captured = reply.to_square if board.is_capture(reply) else None
            board.push(reply)
            assert set(menu) == set(fow_moves(board))
            mask = [is_other_capture(board,move,captured) for move in menu]
            assert c["label"] == mask[menu.index(chess.Move.from_uci(frames[ply+1]["move"]))]
            row.update(reached=float(probabilities[mask].sum()),hasCapture=any(mask))
        rows.append(row)
    # Independently reproduce all values from the first family in each matched panel on this host.
    samples = []
    import hashlib
    for name in ("exchange-0","fullmenu-0",rows[0]["id"]):
        case = specs[name]
        row = SEALED[name]
        native = next(r for r in map(json.loads,(ROOT/case["trace"]).read_text().splitlines()) if r["ply"]==row["ply"])
        seed = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8],"big")^plan["method"]["seed"]
        draws = quantify(seed,plan["method"]["draws"])
        for h,reference in row["scores"].items():
            computed = forecast(native["roots"],row["actions"],row["ply"],draws,int(h),model)
            errors = [abs(a-b) for c,r in zip(computed,reference,strict=True)
                      for k in ("values","followup") for a,b in zip(c[k] or [],r[k] or [],strict=True)]
            assert max(errors)<1e-5
            samples.append(dict(id=name,horizon=int(h),maxError=max(errors)))
    by_seed=defaultdict(list)
    for r in rows:
        by_seed[r["seed"]].append((r["label"]-r["forecast"])**2-(r["label"]-r["reached"])**2)
    assert all(len(v)==2 for v in by_seed.values())
    values = np.array([np.mean(v) for v in by_seed.values()])
    draws = np.random.default_rng(35609).choice(values,(20000,len(values))).mean(axis=1)
    result = dict(cases=rows,forecastReceipt=sha(archive/"forecasts.json"),gradeReceipt=sha(grade_file),
                  implementation=sha(Path(__file__)),parityChecks=samples,
                  unrealizedOpportunity=sum(r["hasCapture"] and not r["label"] for r in rows),
                  legalOpportunities=sum(r["hasCapture"] for r in rows), actualEvents=sum(r["label"] for r in rows),
                  predictedAtOriginal=float(np.mean([r["forecast"] for r in rows])),
                  predictedAtReached=float(np.mean([r["reached"] for r in rows])),
                  reachedBrier=float(np.mean([(r["label"]-r["reached"])**2 for r in rows])),
                  forecastMinusReachedBrier95=np.quantile(draws,[.025,.975]).tolist())
    dest=ROOT/"results"/(ID.replace("sketch5-","local-")+"-attribution.json")
    if dest.exists():
        assert read(dest)==result
    else:
        save(dest,result)
    print(json.dumps({k:v for k,v in result.items() if k!="cases"}))


if __name__=="__main__":
    with compute_slot("check actual private follow-up menus and cross-platform forecasts"):
        SEALED={r["id"]:r for r in read(ROOT/"results"/ID/"forecasts.json")}
        audit()
