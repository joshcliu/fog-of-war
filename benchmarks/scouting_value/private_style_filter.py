"""Fit and evaluate a causal private-view opponent filter on public and forked games."""
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation, position_key, outcome
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot
from research.private_opponent_style import ReplyMixture, LOSS, context, event

PLAN = Path(__file__).with_name("private_style_filter.json")
SEATS = ("white", "black")


def fingerprint(moves):
    return sha256(" ".join(moves[:8]).encode()).hexdigest()


def roster(plan):
    manifest = read(ROOT / plan["public"])
    assert manifest["bothTop20"] and manifest["publicOnly"]
    specs = []
    for s in manifest["games"]:
        path = ROOT / s["path"]
        assert sha(path) == s["sha256"]
        game = read(path)
        pair = "|".join(sorted(s[k + "PlayerId"] for k in SEATS))
        test = int(sha256((plan["id"] + pair).encode()).hexdigest(), 16) % 4 == 0
        specs.append(dict(panel="public", test=test, id=s["id"], path=s["path"], pair=pair,
                          opening=fingerprint([f["move"] for f in game["frames"][1:9]]), sha=s["sha256"]))
    for cohort in plan["linuxFit"] + [plan["linuxTest"]]:
        root = ROOT / "results" / cohort
        p = read(root / "protocol.json")
        assert read(ROOT / "benchmarks/plans" / (cohort + ".json")) == p
        assert (root / "review.json").exists()
        for j in p["jobs"]:
            c = p["cases"][str(j["parent"])]
            folder = Path(p["discovery"]) / c["id"]
            prefix = read(ROOT / folder / "prefix.json")
            branch = root / f"branch-{j['index']:04d}"
            specs.append(dict(panel="linux", test=cohort == plan["linuxTest"], id=cohort + "/" + branch.name,
                              path=str(branch.relative_to(ROOT)), prefix=str(folder), side=c["side"],
                              defender=j["opponent"], job=j, opening=fingerprint([r["move"] for r in prefix]),
                              sha=sha(branch / "moves.jsonl"), resultSha=sha(branch / "result.json")))
    kept, removed = [], Counter()
    for panel in ("public", "linux"):
        current = [s for s in specs if s["panel"] == panel]
        excluded = {s["opening"] for s in current if s["test"]}
        removed[panel] = sum(s["opening"] in excluded and not s["test"] for s in current)
        kept += [s for s in current if s["test"] or s["opening"] not in excluded]
    return kept, dict(removed)


def audited_capture(board, reply):
    target = board.piece_at(reply.to_square)
    symbol = "p" if board.is_en_passant(reply) else target.symbol().lower() if target else "-"
    return {"p": 2, "n": 3, "b": 3, "r": 4, "q": 5, "-": 0}[symbol]


def public_frames(s):
    game = read(ROOT / s["path"])
    frames = game["frames"]
    moves = [f["move"] for f in frames[1:]]
    # Score capture targets independently of the player's projected attack features.
    board = FowBoard()
    losses = []
    counts = Counter({position_key(board): 1})
    assert len(frames) == len(moves) + 1
    for i, uci in enumerate(moves):
        assert observation(board, True) == frames[i]["white"] and observation(board, False) == frames[i]["black"]
        assert outcome(board, counts) is None
        m = board.parse_uci(uci)
        losses.append(audited_capture(board, m))
        board.push(m)
        counts[position_key(board)] += 1
    assert observation(board, True) == frames[-1]["white"] and observation(board, False) == frames[-1]["black"]
    terminal = outcome(board, counts)
    if game["reason"] in ("King capturable", "Threefold repetition", "50-move rule", "Stalemate"):
        assert terminal == (game["result"], game["reason"])
    return frames, moves, losses, 0, {seat: game[other + "PlayerId"]
                                         for seat, other in (("white", "black"), ("black", "white"))}


def linux_frames(s):
    path = ROOT / s["path"]
    prefix = read(ROOT / s["prefix"] / "prefix.json")
    result = read(path / "result.json")
    assert result["job"] == s["job"] and result["status"] == "complete"
    assert sha(path / "moves.jsonl") == s["sha"] and sha(path / "result.json") == s["resultSha"]
    steps = [json.loads(line) for line in (path / "moves.jsonl").read_text().splitlines()]
    board = FowBoard()
    counts = Counter({position_key(board): 1})
    for r in prefix:
        board.push_uci(r["move"])
        counts[position_key(board)] += 1
    white = s["side"] == "white"
    assert white == board.turn
    frames = [{s["side"]: observation(board, white)}]
    moves, losses = [], []
    for e in steps:
        move = board.parse_uci(e["move"])
        losses.append(audited_capture(board, move))
        board.push(move)
        counts[position_key(board)] += 1
        moves.append(e["move"])
        frames.append({s["side"]: observation(board, white)})
    assert outcome(board, counts) == (result["result"], result["reason"])
    return frames, moves, losses, len(prefix), {s["side"]: s["defender"]}


def encode(s):
    frames, moves, losses, offset, defenders = (public_frames if s["panel"] == "public" else linux_frames)(s)
    records = []
    for seat, defender in defenders.items():
        white = seat == "white"
        events, recent = [], deque(maxlen=6)
        for i in range(len(frames) - 2):
            if ((i + offset) % 2 == 0) != white:
                continue
            x = context(frames[i][seat], moves[i], white, offset + i, sum(recent))
            y = event(frames[i + 1][seat], frames[i + 2][seat], white)
            assert (y if y >= 2 else 0) == losses[i + 1]
            events.append((x, y))
            recent.append(int(y >= 2))
        records.append(dict(id=s["id"], seat=seat, defender=defender, events=events,
                            pair=s.get("pair", s["opening"]), opening=s["opening"], test=s["test"], panel=s["panel"]))
    return records


def score(game, model):
    prior = model.start()
    identity = model.heads.index(game["defender"])
    totals = np.zeros(11)
    scored = 0
    for i, (state, y) in enumerate(game["events"]):
        pooled, heads, fixed = model.forecasts(state)
        adaptive = model.predict(state, prior)
        if i >= 4:
            values = np.stack([adaptive, fixed, pooled, heads[identity]])
            assert np.allclose(values.sum(axis=1), 1) and (values > 0).all()
            totals[:4] -= np.log(values[:, y])
            totals[4:8] += (values @ LOSS - LOSS[y]) ** 2
            totals[8] -= np.log(max(1e-300, prior[identity]))
            totals[9] += prior[identity]
            totals[10] += (LOSS[y] >= 3)
            scored += 1
        prior = model.update(state, y, prior)
    return dict(id=game["id"], seat=game["seat"], opening=game["opening"], pair=game["pair"],
                defender=game["defender"], n=scored, replies=len(game["events"]), sums=totals.tolist())


def report(rows, by, seed):
    groups = defaultdict(list)
    for row in rows:
        if row["n"]:
            groups[row[by]].append(np.array(row["sums"]) / row["n"])
    matrix = np.array([np.mean(rows, axis=0) for rows in groups.values()])
    delta = matrix[:, 0] - matrix[:, 1]
    rng = np.random.default_rng(seed)
    boots = rng.choice(delta, (5000, len(delta))).mean(axis=1)
    return dict(groups=len(groups), means=matrix.mean(axis=0).tolist(),
                lossChange=float(delta.mean()), paired95=np.quantile(boots, [.025, .975]).tolist(),
                materialMseChange=float(np.mean(matrix[:, 4] - matrix[:, 5])))


def run():
    p = read(PLAN)
    out = ROOT / "results" / p["id"] / "referee-audited-attempt"
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", p)
    try:
        specs, exclusions = roster(p)
        save(out / "roster.json", specs)
        with ProcessPoolExecutor(4) as pool:
            games = [g for seat_games in pool.map(encode, specs, chunksize=8) for g in seat_games]
        scores = {}
        for panel in ("public", "linux"):
            train = [g for g in games if g["panel"] == panel and not g["test"]]
            test = [g for g in games if g["panel"] == panel and g["test"]]
            assert {g["opening"] for g in train}.isdisjoint(g["opening"] for g in test)
            if panel == "public":
                assert {g["pair"] for g in train}.isdisjoint(g["pair"] for g in test)
            model = ReplyMixture.fit(train)
            weights = out / (panel + "-model.json")
            save(weights, model.artifact())
            model = ReplyMixture.load(read(weights))
            checked = [score(g, model) for g in test]
            save(out / (panel + "-scores.json"), checked)
            breakdown = {k: report(checked, k, p["bootstrapSeed"]) for k in (["opening", "pair"] if panel == "public" else ["opening"])}
            scores[panel] = dict(trainGames=len({g["id"] for g in train}), testGames=len({g["id"] for g in test}),
                                fitTurns=sum(len(g["events"]) for g in train), shortSeats=sum(not r["n"] for r in checked),
                                evaluated=sum(r["n"] for r in checked), styles=len(model.heads), measured=breakdown,
                                sha=sha(weights), passed=all(r["groups"]>=12 and r["paired95"][1]<0 and
                                                          r["materialMseChange"]<0 for r in breakdown.values()))
        result=dict(scores=scores, excludedOpeningOverlap=exclusions, passed=all(s["passed"] for s in scores.values()),
                    capturedLabelsChecked=sum(len(g["events"]) for g in games), rosterSha=sha(out/"roster.json"),
                    pins={str(path.relative_to(ROOT)):sha(path) for path in (PLAN, Path(__file__).resolve(), ROOT/"research/private_opponent_style.py")})
        save(out / "review.json", result)
        print(json.dumps(result))
    except BaseException as exc:
        save(out/"failure.json", {"error": repr(exc)})
        raise


if __name__ == "__main__":
    with compute_slot("private-view persistent opponent filter"):
        run()
