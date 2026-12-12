"""Solve a complete three-ply Fog of War opening with private decision sequences."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import sys
from time import monotonic

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csc_matrix, hstack

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import chess.engine
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha, save
from benchmarks.v5_deadline_reserve.study import read

PLAN = ROOT / "benchmarks/plans/local-v6-opening-equilibrium-2026-11-19.json"
ENGINE = ROOT / "reference/assets/stockfish14"


def legal(board):
    return tuple(sorted(m.uci() for m in referee.fow_moves(board)))


def tree():
    board = referee.FowBoard()
    first = legal(board)
    groups, leaves = {}, []
    black_views = set()
    for a in first:
        board.push_uci(a)
        assert referee.outcome(board, Counter()) is None
        black = legal(board)
        black_view = referee.observation(board, False)
        black_views.add((black_view, black))
        seen_after_own = referee.observation(board, True)
        for b in black:
            board.push_uci(b)
            assert referee.outcome(board, Counter()) is None
            key = (a, seen_after_own, referee.observation(board, True))
            options = legal(board)
            assert groups.setdefault(key, options) == options
            for c in options:
                board.push_uci(c)
                terminal = referee.outcome(board, Counter())
                fen = board.fen(en_passant="fen")
                if not terminal:
                    assert chess.Board(fen).is_valid(), (a, b, c, fen)
                leaves.append((key, b, c, fen, terminal[0] if terminal else None))
                board.pop()
            board.pop()
        board.pop()
    assert len(first) == 20 and len(black_views) == 1
    _, black = next(iter(black_views))
    assert len(black) == 20
    return first, black, groups, leaves


def engine_worker(task):
    depth, fens = task
    out = {}
    with chess.engine.SimpleEngine.popen_uci(str(ENGINE)) as engine:
        engine.configure({"Threads": 1, "Hash": 1})
        for fen in fens:
            answer = engine.analyse(chess.Board(fen), chess.engine.Limit(depth=depth), game=object())
            assert answer["depth"] >= depth
            score = answer["score"].white()
            out[fen] = score.score(mate_score=100000)
    return out


def leaf_scores(leaves, depth):
    fens = sorted({fen for _, _, _, fen, result in leaves if result is None})
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts = pool.map(engine_worker, [(depth, fens[i::4]) for i in range(4)])
        scores = {k: v for part in parts for k, v in part.items()}
    assert len(scores) == len(fens)
    return scores


class OpeningGame:
    def __init__(self, layout, scores):
        self.first, self.black, groups, leaves = layout
        self.views = sorted(groups)
        self.options = groups
        self.sequences = {}
        er, ec, ev = [], [], []

        def flow(row, col, coefficient):
            er.append(row)
            ec.append(col)
            ev.append(coefficient)

        for i in range(len(self.first)):
            flow(0, i, 1)
        n = len(self.first)
        for k, view in enumerate(self.views, 1):
            flow(k, self.first.index(view[0]), -1)
            for c in groups[view]:
                self.sequences[view, c] = n
                flow(k, n, 1)
                n += 1
        self.flow = coo_matrix((ev, (er, ec)), shape=(len(self.views)+1, n)).tocsc()
        self.rhs = np.zeros(len(self.views)+1)
        self.rhs[0] = 1
        rr, cc, vv = [], [], []
        self.payoffs = {}
        terminals = {"1-0": 1., "0-1": -1., "1/2-1/2": 0.}
        for view, b, c, fen, result in leaves:
            payoff = terminals[result] if result else math.tanh(scores[fen]/400)
            rr.append(self.sequences[view, c])
            cc.append(self.black.index(b))
            vv.append(payoff)
            self.payoffs.setdefault(view, {}).setdefault(c, {})[b] = payoff
        assert len(set(zip(rr, cc))) == len(vv)
        self.matrix = coo_matrix((vv, (rr, cc)), shape=(n, len(self.black))).tocsc()

    def solve(self, forced=None):
        n, k = self.matrix.shape
        bounds = [(0, None)] * n + [(None, None)]
        if forced is not None:
            bounds[self.first.index(forced)] = (1., 1.)
        solved = linprog(np.r_[np.zeros(n), -1.],
                         A_eq=hstack((self.flow, csc_matrix((len(self.rhs), 1)))),
                         b_eq=self.rhs, A_ub=hstack((-self.matrix.T, np.ones((k, 1)))),
                         b_ub=np.zeros(k), bounds=bounds, method="highs")
        assert solved.success, solved.message
        x, y = solved.x[:-1], -solved.ineqlin.marginals
        floor, ceiling = self.verify(x, y, forced)
        assert abs(ceiling-floor) < 1.e-6 and abs(floor+solved.fun) < 1.e-6
        return x, y, floor

    def verify(self, x, y, forced=None):
        # Independent best responses using trajectories and explicit per-view choices.
        assert min(x) >= -1.e-8 and min(y) >= -1.e-8 and abs(sum(y)-1) < 1.e-8
        assert np.max(abs(self.flow @ x-self.rhs)) < 1.e-8
        totals = Counter({b: 0. for b in self.black})
        per_first = Counter()
        opponent = dict(zip(self.black, y))
        for view, menu in self.payoffs.items():
            alternatives = []
            for c, leaves in menu.items():
                weight = x[self.sequences[view, c]]
                alternatives.append(sum(opponent[b]*v for b,v in leaves.items()))
                for b, v in leaves.items():
                    totals[b] += weight*v
            per_first[view[0]] += max(alternatives)
        floor = min(totals.values())
        assert abs(floor-min(self.matrix.T @ x)) < 1.e-8
        return floor, max(per_first.values()) if forced is None else per_first[forced]


def distribution(actions, probs):
    return {a:float(p) for a,p in zip(actions,probs) if p > 1.e-10}


def run():
    p = read(PLAN)
    out = ROOT / "results" / p["id"]
    out.mkdir(exist_ok=False)
    # This zero-sum fixture has one Black observation regardless of White's first move.
    toy = np.array([[1.,-1.],[-1.,1.]])
    test = linprog([0,0,-1], A_ub=np.c_[-toy.T, np.ones(2)], b_ub=[0,0],
                   A_eq=[[1,1,0]], b_eq=[1], bounds=[(0,1),(0,1),(None,None)])
    assert test.success and np.allclose(test.x,[.5,.5,0]) and np.allclose(-test.ineqlin.marginals,[.5,.5])

    layout = tree()
    first, black, groups, leaves = layout
    save(out/"tree.json",dict(first=first,black=black,views=[(k,v) for k,v in sorted(groups.items())],leaves=leaves))
    start = monotonic()
    scores = leaf_scores(leaves,p["fitDepth"])
    save(out/"leaf-fit.json",scores)
    training = OpeningGame(layout,scores)
    x,y,value = training.solve()
    white_controls = {a:training.solve(a) for a in first}
    fixed_white = max(first,key=lambda a:white_controls[a][2])
    eye = np.eye(len(black))
    black_values = {b:training.verify(x,eye[i])[1] for i,b in enumerate(black)}
    fixed_black = min(black,key=black_values.get)
    book = dict(first=distribution(first,x[:len(first)]),black=distribution(black,y),responses=[])
    for view in training.views:
        mass = x[first.index(view[0])]
        if mass > 1.e-10:
            actions=groups[view]
            probs=[x[training.sequences[view,c]]/mass for c in actions]
            book["responses"].append(dict(first=view[0],afterOwn=view[1],beforeSecond=view[2],
                                          actions=distribution(actions,probs)))
    save(out/"book.json",book)
    save(out/"fit.json",dict(value=value, fixedWhite=fixed_white,fixedBlack=fixed_black,
         whiteValues={a:v[2] for a,v in white_controls.items()},blackValues=black_values,
         whiteRealization=x.tolist(),blackMix=y.tolist(),
         whiteControls={a:v[0].tolist() for a,v in white_controls.items()},
         policy=sha(out/"book.json"),elapsed=monotonic()-start))
    fitted = sha(out/"fit.json")
    print("Sealed", len(leaves), "leaves,",len(scores),"FENs,",len(groups),"White second-turn histories",flush=True)

    scores = leaf_scores(leaves,p["testDepth"])
    save(out/"leaf-test.json",scores)
    report_results(out, layout, scores, fitted, monotonic()-start)


def report_results(out, layout, scores, fitted, elapsed):
    first, black, groups, leaves = layout
    eye = np.eye(len(black))
    book = read(out/"book.json")
    test_game=OpeningGame(layout,scores)
    sealed=read(out/"fit.json")
    assert fitted==sha(out/"fit.json") and sealed["policy"]==sha(out/"book.json")
    x=np.array(sealed["whiteRealization"]); y=np.array(sealed["blackMix"])
    fixed_white, fixed_black = sealed["fixedWhite"], sealed["fixedBlack"]
    floor, ceiling = test_game.verify(x,y)
    whites={a:test_game.verify(np.array(v),y)[0] for a,v in sealed["whiteControls"].items()}
    blacks={b:-test_game.verify(x,eye[i])[1] for i,b in enumerate(black)}
    outcome={}
    for side,mix,v,controls,best,ref in (("white",book["first"],floor,whites,fixed_white,"e2e4"),
                                        ("black",book["black"],-ceiling,blacks,fixed_black,"d7d5")):
        gain=v-controls[best]
        outcome[side]=dict(firstMix=mix,guaranteedUtility=v,fitSelectedPure=best,
                pureUtility=controls[best],gain=gain,reference=ref,referenceUtility=controls[ref],
                qualifies=bool(sum(w>=.05 for w in mix.values())>=2 and gain>=.025 and v>=controls[ref]))
    report=dict(cases=len(leaves),positions=len(scores),whiteInfosets=len(groups),blackInfosets=1,
                fittedValue=sealed["value"],fitSeconds=sealed["elapsed"],totalSeconds=elapsed,
                comparisons=outcome,fit=fitted,source=sha(Path(__file__)),referee=sha(ROOT/"vendor/mit-starter/referee.py"),
                stockfish=sha(ENGINE),protocol=sha(PLAN),tree=sha(out/"tree.json"),test=sha(out/"leaf-test.json"),
                training=sha(out/"leaf-fit.json"),book=sha(out/"book.json"))
    save(out/"summary.json",report)
    print(json.dumps(outcome),flush=True)


if __name__ == "__main__":
    with compute_slot("Solve the private opening game"):
        if sys.argv[1:] == ["--finish-preserved-report"]:
            out = ROOT/"results"/read(PLAN)["id"]
            pinned = read(out/"report-failure.json")["hashes"]
            assert not (out/"summary.json").exists()
            assert all(sha(out/name)==digest for name,digest in pinned.items())
            report_results(out,tree(),read(out/"leaf-test.json"),pinned["fit.json"],None)
        else:
            assert not sys.argv[1:]
            run()
