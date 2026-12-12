"""Learn what the defender can see and use it to reweight the same searched worlds."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice import reply_support as replies
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("visibility_weights_design.json")


def canonical(text, white):
    return text if white else "".join(text[i ^ 56].swapcase() for i in range(64))


def attacking_rays(target):
    x, y = target % 8, target // 8
    for dx, dy in ((1,0), (-1,0), (0,1), (0,-1), (1,1), (1,-1), (-1,1), (-1,-1)):
        ray = []
        for step in range(1, 8):
            i, j = x+step*dx, y+step*dy
            if not (0 <= i < 8 and 0 <= j < 8):
                break
            ray.append((j*8+i, step))
        yield dx, dy, ray


RAYS = [list(attacking_rays(sq)) for sq in chess.SQUARES]


def threat_class(target, board, stale):
    """Visible, screened by fog, or recently seen attacker of this occupied square."""
    best = 0
    for pos in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[target]):
        if board[pos] == "n":
            return 3
        if board[pos] == "?" and stale[pos] == "n":
            best = 1
    for dx, dy, ray in RAYS[target]:
        obscured = False
        for pos, step in ray:
            piece = board[pos]
            roles = ("bq" if dx and dy else "rq") + ("k" if step == 1 else "")
            if step == 1 and dx and dy == 1:
                roles += "p"
            if piece == "?":
                if stale[pos] in roles:
                    best = max(best, 1)
                obscured = True
            elif piece in roles:
                best = max(best, 2 if obscured else 3)
                break
            elif piece != "-":
                break
    return best


def private_features(history, white, uci, ply):
    """Construct the projected board from our knowledge before the proposed action."""
    board = list(canonical(history[-1], white))
    recent = ["?"]*64
    for text in history[-17:]:
        for sq, ch in enumerate(canonical(text, white)):
            if ch != "?":
                recent[sq] = ch
    m = chess.Move.from_uci(uci)
    flip = 0 if white else 56
    origin, dest = m.from_square ^ flip, m.to_square ^ flip
    piece = board[origin]
    assert piece in "PNBRQK" and not board[dest].isupper()
    if piece == "K" and abs(dest-origin) == 2:
        rook, rook_to = (7,5) if dest > origin else (0,3)
        assert board[rook] == "R"
        board[rook], board[rook_to] = "-", "R"
    if piece == "P" and origin % 8 != dest % 8 and board[dest] == "-":
        board[dest-8] = "-"
    board[origin] = "-"
    board[dest] = chess.piece_symbol(m.promotion).upper() if m.promotion else piece
    features = {}
    for sq, ch in enumerate(board):
        if ch.isupper():
            features[sq ^ flip] = [ch, sq//8, ply//16, threat_class(sq, board, recent), int(sq == dest), sq % 8]
    return features


def keys(features):
    for length in (1, 2, 3, 4, 6):
        yield "/".join(map(str, features[:length]))


def train(p):
    source = ROOT/p["teacher"]
    games = [g for g in read(source/"protocol.json")["games"] if g["split"] == "train" and g["opponent"] == "selfplay"]
    counts = defaultdict(lambda: [0,0])
    training_pins = {}
    examples = 0
    for g in games:
        game = source/f"game-{g['index']:04d}"
        files = [game/f"{side}-private.json" for side in ("white","black")]
        training_pins.update({str(f.relative_to(ROOT)):sha(f) for f in files})
        for_white, for_black = map(read, files)
        for white, us, them in ((True,for_white,for_black), (False,for_black,for_white)):
            for i in range(16 + int(not white), min(96, len(them["observations"])-1), 8):
                features = private_features(us["observations"][max(0,i-16):i+1], white, us["ownMoves"][str(i)], i)
                post = them["observations"][i+1]
                for sq, terms in features.items():
                    symbol = terms[0] if white else terms[0].lower()
                    assert us["observations"][i+1][sq] == symbol and post[sq] in (symbol, "?")
                    visible = int(post[sq] != "?")
                    for k in keys(terms):
                        counts[k][0] += visible
                        counts[k][1] += 1
                examples += 1
    assert len(games) == 288
    return dict(counts=counts, positions=examples, games=len(games)), training_pins


def initialize(model, reply):
    global table
    table = read(model)["counts"]
    replies.start(reply)


def predict(roots, move, side, ply, features, pre_view):
    squares = sorted(features)
    targets = []
    for sq in squares:
        q = .5
        for k in keys(features[sq]):
            visible, total = table.get(k,(0,0))
            q = (visible+8*q)/(total+8)
        targets.append(q)
    cache, masks, probs, multiplicities = {}, [], [], []
    terminal = 0
    for fen, n in Counter(roots).items():
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == pre_view
        m = chess.Move.from_uci(move)
        assert m in fow_moves(board)
        defender = not side
        prior = observation(board, defender)
        rights = int(board.castling_rights & board.occupied_co[defender])
        board.push(m)
        assert sorted(chess.SquareSet(board.occupied_co[side])) == squares
        menu = fow_moves(board)
        if board.is_attacked_by(defender, board.king(side)) or board.halfmove_clock >= 100 or not menu:
            terminal += n
            continue
        view = observation(board, defender)
        key = prior, view, rights
        if key not in cache:
            tracker = ObservationTracker(defender, rights=rights)
            tracker.observe(prior)
            tracker.observe(view)
            cache[key] = replies.distribution(tracker, ply+1)
        assert set(cache[key]) == {m.uci() for m in menu}
        masks.append([view[s] != "?" for s in squares])
        probs.append(cache[key])
        multiplicities.append(n)
    arms, visibility = {}, {}
    if not masks:
        return dict(arms={k:{replies.END:1.} for k in ("uniform","weighted")}, visibility={}, live=0)
    masks = np.array(masks, dtype=float)
    uniform = np.array(multiplicities)/sum(multiplicities)
    rates = uniform @ masks
    varying = (masks.min(0) != masks.max(0))
    ratios = np.ones(len(uniform))
    if varying.any():
        q, t, v = rates[varying], np.array(targets)[varying], masks[:,varying]
        ratios = .5 + .5*np.where(v, t/q, (1-t)/(1-q)).mean(1)
    weights = uniform * ratios
    assert abs(sum(weights)-1)<1e-8 and ratios.min() >= .5
    end_mass = terminal/len(roots)
    for name, masses in (("uniform",uniform), ("weighted",weights)):
        a = Counter({replies.END:end_mass})
        for mass, dist in zip(masses, probs, strict=True):
            a.update({m:(1-end_mass)*mass*value for m,value in dist.items()})
        assert abs(sum(a.values())-1)<1e-8
        arms[name] = a
        visibility[name] = dict(zip(map(str,squares), masses @ masks, strict=True))
    return dict(arms=arms, visibility=visibility, live=sum(multiplicities), essFraction=1/float(uniform @ (ratios**2)))


def select(task):
    path, own_views, study = task
    spec = read(path/"spec.json")
    white = spec["color"] == "white"
    records = [json.loads(l) for l in (path/"candidate.jsonl").read_text().splitlines()]
    out = []
    for lo, hi in ((16,39), (40,63), (64,95)):
        group = [r for r in records if lo <= r["ply"] <= hi]
        r = min(group, key=lambda r:sha256(f"{study}/{path.parent.name}/{r['ply']}".encode()).digest()) if group else None
        base = dict(game=str(path.relative_to(ROOT)), seed=spec["seed"], phase=lo)
        if not r or r["source"] != "search" or r["error"] or not r["roots"]:
            out.append(dict(**base, status="no turn" if not r else "unavailable"))
            continue
        ply = r["ply"]
        history = own_views[max(0,ply-16):ply+1]
        features = private_features(history, white, r["move"], ply)
        pred = predict(r["roots"], r["move"], white, ply, features, history[-1])
        out.append(dict(**base, status="sealed", ply=ply, roots=len(r["roots"]), move=r["move"],
                        defender="black" if white else "white", **pred))
    return out


def grade(sealed, seed):
    outcomes = []
    for r in sealed:
        if r["status"] != "sealed":
            continue
        frames = read(ROOT/r["game"]/"replay.json")["frames"]
        i = r["ply"]
        assert frames[i+1]["move"] == r["move"]
        label = frames[i+2]["move"] if i+2 < len(frames) else replies.END
        row = {k:r[k] for k in ("game","seed","phase","ply","roots","live","move")}
        row.update(label=label, supported=r["arms"]["uniform"].get(label,0.)>0, ess=r.get("essFraction"))
        for arm, dist in r["arms"].items():
            row[arm] = replies.measures(dist,label)
            if r["live"]:
                view = frames[i+1][r["defender"]]
                row[arm]["visibility"] = np.mean([(q-(view[int(s)]!="?"))**2
                                                  for s,q in r["visibility"][arm].items()]).item()
        outcomes.append(row)
    live = [r for r in outcomes if r["live"] and r["roots"]>32 and r["label"]!=replies.END]
    groups = defaultdict(list)
    for r in live:
        groups[r["seed"]].append([r["uniform"][k]-r["weighted"][k] for k in ("visibility","brier")])
    sums = np.array([np.sum(g,axis=0) for g in groups.values()])
    sizes = np.array([len(g) for g in groups.values()])
    draws = np.random.default_rng(seed).integers(0,len(groups),(20000,len(groups)))
    boot = sums[draws].sum(1)/sizes[draws].sum(1)[:,None]
    gains = {k:dict(mean=sums[:,i].sum()/sizes.sum(), paired95=np.quantile(boot[:,i],[.025,.975]).tolist())
             for i,k in enumerate(("visibility","brier"))}
    return dict(counts=dict(Counter(r["status"] for r in sealed)), terminal=sum(r["label"]==replies.END for r in outcomes),
                scoredWide=len(live), seedFamilies=len(groups), supportedWide=sum(r["supported"] for r in live),
                meanEffectiveFraction=np.mean([r["ess"] for r in live]), gains=gains,
                passed=len(groups)>=40 and all(v["paired95"][0] > 0 for v in gains.values()), cases=outcomes)


def main():
    p = read(DESIGN)
    output = ROOT/"results"/p["id"]
    model, training_pins = train(p)
    save(output/"model.json",model)
    games = sorted((ROOT/p["transfer"]).glob("population-*/game"))
    assert len(games)==100
    # The forecasting processes receive only the appropriate private stream.
    tasks = [(g,[f[read_spec["color"]] for f in read(g/"replay.json")["frames"]],p["id"])
             for g in games for read_spec in [read(g/"spec.json")]]
    files = [DESIGN,Path(__file__),Path(replies.__file__),ROOT/p["replyModel"],ROOT/p["teacher"]/"protocol.json",
             ROOT/"research/full_menu_player.py", ROOT/"vendor/mit-starter/referee.py", ROOT/"vendor/mit-starter/uniform_random.py",
             *(g/f for g in games for f in ("candidate.jsonl","spec.json","replay.json"))]
    pins = {**training_pins, **{str(f.relative_to(ROOT)):sha(f) for f in files}}
    save(output/"pins.json",pins)
    with ProcessPoolExecutor(6,initializer=initialize,initargs=(output/"model.json",p["replyModel"])) as pool:
        panels = list(pool.map(select,tasks))
    save(output/"forecasts.json",[r for panel in panels for r in panel])
    report=grade(read(output/"forecasts.json"),p["seed"])
    assert all(sha(ROOT/f)==h for f,h in pins.items())
    report.update(forecastSha256=sha(output/"forecasts.json"), modelSha256=sha(output/"model.json"),
                  pinsSha256=sha(output/"pins.json"),trainingPositions=model["positions"])
    save(output/"review.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="cases"}))


if __name__ == "__main__":
    with compute_slot("fit defender visibility on private teacher streams and forecast v5 replies"):
        main()
