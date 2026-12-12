"""Forecast the fate of each friendly piece from a moving player's private information."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("piece_hazard_design.json")
NAME = "Fogitos v5 — combined correctness repair"
VALUE = [0, 1, 3, 3, 5, 9, 0]
ROLES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def follow(square, symbol, move, own_king):
    if square == move.from_square:
        return move.to_square
    if symbol.lower() == "r" and move.from_square == own_king and abs(move.to_square-own_king) == 2:
        kingside = move.to_square > own_king
        if square == own_king + (3 if kingside else -4):
            return own_king + (1 if kingside else -1)
    return square


def private_board(view, side):
    board = chess.Board(None)
    fog = 0
    for square, char in enumerate(view):
        if char == "?":
            fog |= chess.BB_SQUARES[square]
        elif char != "-":
            board.set_piece_at(square, chess.Piece.from_symbol(char))
    board.turn = side
    board.castling_rights = board.rooks & chess.BB_CORNERS
    return board, fog


def make_features(views, ply, side, action, roots):
    view = views[ply]
    board, fog = private_board(view, side)
    originals = [(sq, board.piece_at(sq)) for sq in chess.scan_forward(board.occupied_co[side])
                 if board.piece_type_at(sq) in ROLES]
    positions = [follow(sq, piece.symbol(), action, board.king(side)) for sq, piece in originals]
    if board.piece_type_at(action.from_square) == chess.PAWN and board.piece_type_at(action.to_square) is None:
        if chess.square_file(action.from_square) != chess.square_file(action.to_square):
            board.ep_square = action.to_square
    took = board.is_capture(action)
    board.push(action)
    own_material = sum(VALUE[p.piece_type] for p in board.piece_map().values() if p.color == side)
    history = {}
    for past in range(max(0, ply-12), ply):
        for sq, char in enumerate(views[past]):
            if view[sq] != "?" or char == "?":
                continue
            if char != "-" and char.isupper() != side:
                history[sq] = (chess.Piece.from_symbol(char), ply-past)
            else:
                history.pop(sq, None)
    ghost = board.copy(stack=False)
    for sq, (piece, age) in history.items():
        if board.piece_at(sq) is None:
            ghost.set_piece_at(sq, piece)
    root_sums = np.zeros((len(originals), 4))
    for fen, count in Counter(roots).items():
        world = FowBoard(fen)
        assert world.turn == side and world.occupied_co[side] == sum(
            chess.BB_SQUARES[sq] for sq, c in enumerate(view) if c not in "-?" and c.isupper() == side)
        assert world.is_pseudo_legal(action)
        world.push(action)
        unsafe = world.is_attacked_by(not side, world.king(side))
        for i, ((_, piece), loc) in enumerate(zip(originals, positions)):
            assert world.piece_at(loc) == piece
            attackers = world.attackers_mask(not side, loc)
            gap = max((VALUE[piece.piece_type] - VALUE[world.piece_type_at(a)]
                       for a in chess.scan_forward(attackers) if world.piece_type_at(a) != chess.KING), default=0)
            root_sums[i] += count * np.array([bool(attackers), bool(attackers and not world.is_attacked_by(side,loc)),
                                              max(0,gap)/9, unsafe])
    root_sums /= max(len(roots),1)
    past_material = []
    for old in views[max(0,ply-6):ply+1]:
        past_material.append(sum(VALUE[chess.Piece.from_symbol(c).piece_type] for c in old
                                 if c not in "?-" and c.isupper() == side))
    recent_loss = sum(max(0,x-y) for x,y in zip(past_material,past_material[1:]))
    features = []
    for i, ((square,piece), loc) in enumerate(zip(originals, positions)):
        visible_attackers = board.attackers_mask(not side,loc)
        defended = board.is_attacked_by(side,loc)
        base = [*(piece.piece_type == k for k in ROLES), loc != square, min(ply/100,1.5),
                abs(chess.square_rank(loc)-3.5)/3.5, abs(chess.square_file(loc)-3.5)/3.5,
                defended, bool(visible_attackers), bool(board.attackers_mask(not side,loc,board.occupied|fog)),
                bool(visible_attackers and not defended), took, own_material/39]
        tree = [*root_sums[i], len(roots)/32., not roots]
        # Treat each potential attacker individually, so speculative ghosts cannot block one another.
        weighted = []
        for sq,(p,age) in history.items():
            if ghost.piece_at(sq) == p and ghost.attackers_mask(not side,loc,board.occupied|chess.BB_SQUARES[sq]) & chess.BB_SQUARES[sq]:
                weighted.append((2**(-age/4), VALUE[p.piece_type]))
        remembered = [max((w for w,_ in weighted),default=0.), sum(w for w,_ in weighted),
                      sum(w*max(0,VALUE[piece.piece_type]-val)/9 for w,val in weighted),
                      recent_loss/9, bool(weighted and not defended)]
        features.append([*base,*tree,*remembered])
    return originals, positions, features


def private_fates(views, own_moves, ply, side, originals, positions):
    fates = []
    king = "K" if side else "k"
    for (_,piece), location in zip(originals,positions):
        death = 0
        for step in range(ply+2,min(len(views),ply+7)):
            if step-1 in own_moves:
                location = follow(location, piece.symbol(), own_moves[step-1], views[step-1].index(king))
            if views[step][location] != piece.symbol():
                assert step-1 not in own_moves
                death = step-ply
                break
        fates.append(death)
    return fates


def identities(frames):
    """Omniscient scoring only. Assign an identity to each unit before replaying captures."""
    board = FowBoard()
    tags = {sq:sq for sq in board.piece_map()}
    layouts = [tags.copy()]
    for frame in frames[1:]:
        move = chess.Move.from_uci(frame["move"])
        assert move in fow_moves(board)
        if board.is_en_passant(move):
            tags.pop(move.to_square + (-8 if board.turn else 8))
        if board.is_castling(move):
            rank = chess.square_rank(move.from_square)
            kingside = board.is_kingside_castling(move)
            tags[chess.square(5 if kingside else 3,rank)] = tags.pop(chess.square(7 if kingside else 0,rank))
        tags[move.to_square] = tags.pop(move.from_square)
        board.push(move)
        assert set(tags) == set(board.piece_map())
        layouts.append(tags.copy())
    return layouts


def cases(design):
    panel = read(ROOT/design["testRoster"])["cases"]
    test = [(ROOT/c["game"],c["color"],"candidate",c["seed"],c["opponent"],"test") for c in panel]
    def opening(g):
        return tuple(f["move"] for f in read(g/"replay.json")["frames"][1:9])
    banned = {opening(row[0]) for row in test}
    seeds = {r[3] for r in test}
    train, dropped = [], 0
    for study in design["trainCohorts"]:
        for launch in sorted((ROOT/"results"/study).glob("*/population-*/game/opponent.launch.json")):
            if read(launch)["candidate"] != NAME:
                continue
            game = launch.parent
            spec = read(game/"spec.json")
            if spec["seed"] in seeds or opening(game) in banned:
                dropped += 1
                continue
            side = "black" if spec["color"] == "white" else "white"
            train.append((game,side,"opponent",spec["seed"],study,"train"))
    assert train and len(test)==48
    return train+test,dropped


def process(case):
    game, color, actor, seed, style, split = case
    side = color == "white"
    assert read(game/(actor+".launch.json"))["candidate"] == NAME
    frames = read(game/"replay.json")["frames"]
    views = [f[color] for f in frames]
    own = {i:chess.Move.from_uci(frames[i+1]["move"]) for i in range(int(not side), len(frames)-1, 2)}
    data, audit = [], []
    for line in (game/(actor+".jsonl")).read_text().splitlines():
        row = json.loads(line)
        p = row["ply"]
        if p < 8:
            continue
        assert row["move"] == own[p].uci()
        roots = row["roots"]
        assert len(roots) <= 32
        originals, next_sq, x = make_features(views[:p+1],p,side,own[p],roots)
        deaths = private_fates(views,own,p,side,originals,next_sq)
        for i, ((sq,piece), loc) in enumerate(zip(originals,next_sq)):
            data.append(dict(p=p, square=sq, role=piece.symbol(), move=own[p].uci(), to=loc,
                             death=deaths[i], features=x[i], roots=len(roots)))
        audit.extend((p,sq,death) for (sq,piece),death in zip(originals,deaths))
    layouts = identities(frames)
    for p,sq,death in audit:
        tag = layouts[p][sq]
        oracle = next((step-p for step in range(p+1,min(len(frames),p+7)) if tag not in layouts[step].values()),0)
        assert death == oracle
    return dict(game=str(game.relative_to(ROOT)), side=color, seed=seed, style=style, split=split,
                opening=" ".join(f["move"] for f in frames[1:9]), data=data,
                pins={str(f.relative_to(ROOT)):sha(f) for f in (game/(actor+".launch.json"), game/(actor+".jsonl"),game/"replay.json")})


def model_fit(x, y, n):
    mean = x[:,:n].mean(0)
    scale = x[:,:n].std(0)
    scale[scale < 1e-7] = 1.
    z = (x[:,:n]-mean)/scale
    z = np.column_stack((np.ones(len(z)), z))
    penalty = np.r_[0., np.full(n,4.)]
    params = np.zeros(n+1)
    def loss(coef):
        logits = z@coef
        return np.logaddexp(0,logits).sum()-y@logits+.5*np.dot(penalty,coef**2)
    for _ in range(80):
        probs = np.exp(-np.logaddexp(0,-(z@params)))
        grad = z.T@(probs-y) + penalty*params
        if np.max(np.abs(grad))/len(y) < 1e-8:
            break
        hessian = z.T@((probs*(1-probs))[:,None]*z) + np.diag(penalty)
        step = np.linalg.solve(hessian,grad)
        previous = loss(params)
        rate = 1.
        while loss(params-rate*step)>previous:
            rate *= .5
            assert rate >= 1e-9
        params -= rate*step
    else:
        raise ArithmeticError("logistic fit did not converge")
    return dict(n=n,mean=mean.tolist(),scale=scale.tolist(),weights=params.tolist())


def predict(model, x):
    z = (x[:,:model["n"]]-model["mean"])/model["scale"]
    return np.exp(-np.logaddexp(0,-(model["weights"][0] + z@model["weights"][1:])))


def main():
    from concurrent.futures import ProcessPoolExecutor
    design = read(DESIGN)
    roster, dropped = cases(design)
    out = ROOT/"results"/design["id"]
    assert not out.exists()
    with ProcessPoolExecutor(max_workers=4) as pool:
        games = list(pool.map(process,roster))
    rows = [dict(g=i,**r) for i,g in enumerate(games) for r in g["data"]]
    x = np.asarray([r["features"] for r in rows],float)
    assert x.shape[1]==25
    y = np.asarray([float(r["death"]>0) for r in rows])
    train = np.asarray([games[r["g"]]["split"]=="train" for r in rows])
    models = {name:model_fit(x[train],y[train],n) for name,n in (("current",14),("roots",20),("memory",25))}
    test = [r for r,t in zip(rows,train) if not t]
    pred = {name:predict(m,x[~train]) for name,m in models.items()}
    labels = y[~train]
    errors = {k:(v-labels)**2 for k,v in pred.items()}
    held_seeds = np.array([games[r["g"]]["seed"] for r in test])
    def summarize(mask):
        groups = np.unique(held_seeds[mask])
        if not len(groups):return dict(n=0)
        draws = np.random.default_rng(908184731).integers(len(groups),size=(20000,len(groups)))
        ns = np.array([np.sum(mask & (held_seeds==s)) for s in groups])
        gains = {}
        for k in ("current","roots"):
            per = np.array([(errors[k]-errors["memory"])[mask & (held_seeds==s)].sum() for s in groups])
            sample = per[draws].sum(1)/ns[draws].sum(1)
            gains[k] = dict(reduction=float(per.sum()/ns.sum()),ci95=np.quantile(sample,[.025,.975]).tolist())
        return dict(n=int(mask.sum()),deaths=int(labels[mask].sum()),families=len(groups),
                    brier={k:float(e[mask].mean()) for k,e in errors.items()},gains=gains)
    all_rows = np.ones(len(test),bool)
    moved = np.array([r["square"]!=r["to"] for r in test])
    groups = {"all":all_rows,"moved":moved,"stationary":~moved,"empty":np.array([r["roots"]==0 for r in test])}
    styles = {g["style"] for g in games if g["split"]=="test"}
    groups.update({s:np.array([games[r["g"]]["style"]==s for r in test]) for s in styles})
    report = {name:summarize(mask) for name,mask in groups.items()}
    passed = all(report["all"]["gains"][k]["ci95"][0]>0 for k in ("current","roots")) and all(
        report[s]["gains"]["roots"]["reduction"]>=0 for s in styles)
    out.mkdir()
    save(out/"model.json",models)
    forecasts = [dict(**{k:v for k,v in r.items() if k!="features"},risks={k:float(v[i]) for k,v in pred.items()})
                 for i,r in enumerate(test)]
    save(out/"predictions.json",forecasts)
    save(out/"games.json",[{k:v for k,v in g.items() if k!="data"} for g in games])
    opens = {}
    for g in games:
        if g["split"]=="test":opens.setdefault(g["opening"],set()).add(g["seed"])
    result = dict(trainGames=sum(g["split"]=="train" for g in games),heldGames=len(roster)-sum(g["split"]=="train" for g in games),
                  droppedTrainGames=dropped,trainExamples=int(train.sum()),verifiedPieceTrajectories=len(rows),
                  heldOpeningsSharedAcrossSeeds=sum(len(v)>1 for v in opens.values()),heldDistinctOpenings=len(opens),
                  summary=report,passed=passed,code=sha(Path(__file__)),design=sha(DESIGN),forecasts=sha(out/"predictions.json"))
    save(out/"review.json",result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("measure private piece survival and audit identity tracking"):
        main()
