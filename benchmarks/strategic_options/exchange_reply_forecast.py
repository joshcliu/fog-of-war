"""Check private, recognizable exchanges against actual replies on archived branches."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import root_weights, tracker
from benchmarks.strategic_options.reply_forecasts import PLAN, TERMINAL
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import ending, reply_edges
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("exchange-reply-forecast.json")
VALUE = (0, 1, 3, 3, 5, 9, 1000)


def exchange_gain(board, move, visible):
    side = board.turn
    if not board.is_capture(move) and not move.promotion:
        return 0
    victim = board.piece_type_at(move.to_square)
    captured = 1 if board.is_en_passant(move) else VALUE[victim or 0]
    gain = captured + (VALUE[move.promotion] - 1 if move.promotion else 0)
    # Fog reveals our own piece, its target and the path to a known slider.
    # A hidden intervening square precludes certifying the recapture.
    board.push(move)
    try:
        known = visible | chess.BB_SQUARES[move.to_square] | chess.BB_SQUARES[move.from_square]
        for square in chess.scan_forward(board.attackers_mask(not side, move.to_square) & known):
            if not (chess.between(square, move.to_square) & ~known):
                return gain - VALUE[board.piece_type_at(move.to_square)]
        return gain
    finally:
        board.pop()


def predict(roots, weights, move, odds, head):
    mix = [defaultdict(float),defaultdict(float)]
    live = [(FowBoard(f),w) for f,w in zip(roots,weights,strict=True)]
    live = [(b,w) for b,w in live if ending(b,b.turn) is None]
    denom = sum(w for b,w in live)
    assert denom > 0
    changed_mass = 0.
    for b,w in live:
        mass = w / denom
        side = b.turn
        m = b.parse_uci(move)
        assert m in fow_moves(b)
        b.push(m)
        if ending(b,side) is not None:
            for dist in mix: dist[TERMINAL] += mass
            continue
        seen = sum(1 << i for i,t in enumerate(observation(b,b.turn)) if t != "?")
        base = reply_edges(b,odds,head)
        gains = [exchange_gain(b,reply,seen) for reply,_ in base]
        best = max(gains)
        group = sum(p for (_,p),g in zip(base,gains,strict=True) if g == best)
        if best >= 3 and group < 1 - 1e-10:
            changed_mass += mass
        for (reply,p),g in zip(base,gains,strict=True):
            revised = p if best < 3 else .5*p + (.5*p/group if g == best else 0.)
            mix[0][reply.uci()] += mass*p
            mix[1][reply.uci()] += mass*revised
    assert all(abs(sum(d.values())-1)<1e-10 for d in mix) and mix[0].keys() == mix[1].keys()
    return dict(base=mix[0],exchange=mix[1],changedRootMass=changed_mass)


def run():
    design = read(DESIGN)
    out = ROOT/"results"/design["id"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",design)
    previous = read(PLAN)["cases"].values()
    used_seeds = {c["originSeed"] for c in previous}
    used_openings = {c["opening"] for c in previous}
    odds_path,head_path = model_paths()
    odds,head = read(odds_path),read(head_path)["weights"]
    forecasts, plans = {}, {}
    reasons = Counter()
    pins = {str(f.relative_to(ROOT)):sha(f) for f in [DESIGN,PLAN,Path(__file__),odds_path,head_path]}
    for name in design["archives"]:
        root = ROOT/"results"/name
        p = plans[name] = read(root/"protocol.json")
        assert (root/"review.json").exists()
        pins[str((root/"protocol.json").relative_to(ROOT))] = sha(root/"protocol.json")
        for idx,c in p["cases"].items():
            if c["opening"] in used_openings or c["originSeed"] in used_seeds:
                reasons["overlap"] += 1
                continue
            folder = ROOT/c["sourceFolder"]
            replay = read(folder/"replay.json")
            side = c["side"]
            views = [f[side] for f in replay["frames"][:c["ply"]+1]]
            row = next((r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())
                        if r["ply"] == c["ply"]),None)
            launch = read(folder/"candidate.launch.json")
            if (row is None or not row.get("roots") or row["move"] != c["native"] or
                    launch["candidate"] != replay[side] or c["ply"]%2 != int(side=="black")):
                reasons["no verified acting roots"] += 1
                continue
            assert replay["frames"][c["ply"]+1]["move"] == c["native"]
            assert all(observation(FowBoard(f),side=="white")==views[-1] for f in row["roots"])
            prior = tracker(side=="white")
            for v in views: prior.observe(v)
            weights = root_weights(prior,row["roots"])
            actions = {a:predict(row["roots"],weights,a,odds,head) for a in c["actions"]}
            forecasts[f"{name}/{idx}"] = actions
            used_seeds.add(c["originSeed"]);used_openings.add(c["opening"])
            for f in [folder/"candidate.jsonl",folder/"candidate.launch.json",folder/"replay.json"]:
                pins[str(f.relative_to(ROOT))] = sha(f)
    save(out/"forecasts.json",forecasts)
    save(out/"pins.json",pins)
    by_origin, by_op = defaultdict(list),defaultdict(list)
    examples = []
    for name,p in plans.items():
        root = ROOT/"results"/name
        for j in p["jobs"]:
            idx = str(j["parent"])
            ident = f"{name}/{idx}"
            if ident not in forecasts:continue
            c = p["cases"][idx]
            with (root/f"branch-{j['index']:04d}"/"moves.jsonl").open() as stream:
                first = json.loads(next(stream))["move"]
                second = next(stream,None)
            reply = json.loads(second)["move"] if second else TERMINAL
            assert first == c["actions"][j["action"]]
            d = forecasts[ident][first]
            row = dict(origin=ident,first=first,reply=reply,opponent=j["opponent"],repeat=j["repeat"])
            for which in ("base","exchange"):
                dist = d[which]
                prob = dist.get(reply,0)
                row[which] = dict(loss=-math.log(max(1e-6,prob)),top=max(sorted(dist),key=dist.get)==reply,supported=prob>0)
            delta = row["base"]["loss"]-row["exchange"]["loss"]
            by_origin[ident].append(delta)
            by_op[j["opponent"]].append(delta)
            examples.append(row)
    changes = np.array([mean(v) for v in by_origin.values()])
    assert set(by_origin)==set(forecasts)
    rng = np.random.default_rng(847917)
    lo,hi = np.quantile(changes[rng.integers(len(changes),size=(20000,len(changes)))].mean(axis=1),[.025,.975])
    arms = {w:dict(logLoss=mean(r[w]["loss"] for r in examples),top=sum(r[w]["top"] for r in examples),
                   supported=sum(r[w]["supported"] for r in examples)) for w in ("base","exchange")}
    summary = dict(origins=len(changes),decisions=len(examples),skipped=reasons,arms=arms,meanOriginGain=float(changes.mean()),
                   gain95=[float(lo),float(hi)],byOpponentGain={k:mean(v) for k,v in by_op.items()},
                   passed=bool(len(changes)>=16 and lo>0 and all(mean(v)>0 for v in by_op.values())))
    save(out/"review.json",dict(summary,rows=examples,forecastHash=sha(out/"forecasts.json")))
    print(summary)


if __name__ == "__main__":
    with compute_slot("validate privately recognizable exchanges against independent reply archives"):
        run()
