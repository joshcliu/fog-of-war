"""Describe multi-move opening families in archived fog games and orthodox Stockfish."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import mean, median

import chess
import chess.engine
import numpy as np

from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.audit_prepared_repertoire import ARCHIVE, META
from benchmarks.greek_gift_model.opening_book import OpeningBook

ROOT = Path(__file__).resolve().parents[2]
BOOK = ROOT / "results/sketch5-v7-connected-book-200-2026-11-22-v1"
OUT = ROOT / "results/local-v7-fog-opening-families-2026-11-22-v1"
ENGINE = ROOT / "reference/assets/stockfish14"
HORIZONS = (8, 12, 16)
CONTRASTS = [
    ("white", "d2d4 c1f4 e2e3", "d2d4 c2c4 c4d5"),
    ("white", "d2d4 b1c3 e2e4", "d2d4 b1c3 c1f4"),
    ("black", "g8f6 g7g6 f8g7", "c7c6 d7d5 g7g6"),
]

def read(path):
    return json.loads(path.read_bytes())

def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")

def games():
    manifest = {r["id"]: r for r in read(META.parent / "manifest.json")["games"]}
    for g in read(ARCHIVE):
        ref = manifest[g["id"]]
        raw = (ROOT / ref["path"]).read_bytes()
        assert sha256(raw).hexdigest() == ref["sha256"]
        yield "Greek Gift v30", json.loads(raw), g["side"], g["rows"]
    for line in (BOOK / "match-closed.jsonl").read_text().splitlines():
        audit = json.loads(line)
        assert audit["ok"]
        row = audit["row"]
        with gzip.open(BOOK / "match" / row["id"] / "replay.json.gz") as f:
            game = json.load(f)
        game["id"] = row["id"]
        yield "book + v7", game, row["color"], None

def record(cohort, game, side, known):
    opponent = "black" if side == "white" else "white"
    team = game[opponent] if known is not None else "frozen v7"
    points = {"1-0": 1, "0-1": 0, "1/2-1/2": .5}[game["result"]]
    history = OpeningBook({}, side, 0)
    row = dict(id=game["id"], cohort=cohort, side=side, team=team,
               version=str(game.get(opponent + "Version", "v7")), reason=game["reason"],
               points=points if side == "white" else 1-points, own=[], keys=[], views=[], handoff={})
    frames = game["frames"]
    board = chess.Board()
    valid = True
    for ply, frame in enumerate(frames[:max(HORIZONS)+1]):
        assert ply == frame["ply"]
        if ply and valid:
            move = chess.Move.from_uci(frame["move"])
            valid = move in board.legal_moves
            if valid:
                board.push(move)
                assert "".join(p.symbol() if (p:=board.piece_at(sq)) else "-" for sq in chess.SQUARES) == frame["board"]
        if ply in HORIZONS:
            row["handoff"][ply] = dict(fen=board.fen() if valid else None,
                                      sightEdge=frame[opponent].count("?")-frame[side].count("?"))
        if ply % 2 == int(side == "black") and ply < len(frames)-1 and ply < max(HORIZONS):
            views = [f[side] for f in frames[max(0,ply-1):ply+1]]
            key = history.observe(views)
            action = frames[ply+1]["move"]
            t = len(row["own"])
            if known:
                assert (known[t]["key"], known[t]["action"]) == (key,action)
            row["views"].append(board.fen() if valid else None)
            row["own"].append(action)
            row["keys"].append(key)
            history.commit(action)
    return row

def engine_scores(work):
    out = {}
    with chess.engine.SimpleEngine.popen_uci(str(ENGINE)) as engine:
        engine.configure({"Threads":1, "Hash":16})
        for fen in work:
            board = chess.Board(fen)
            info = engine.analyse(board, chess.engine.Limit(depth=13), game=object())
            out[fen] = info["score"].white().score(mate_score=10000)
    return out

def summary(group, scores, ply):
    evaluated, sight = [], []
    for r in group:
        point = r["handoff"].get(ply)
        if point:
            sight.append(point["sightEdge"])
            if point["fen"]:
                evaluated.append((1 if r["side"]=="white" else -1)*scores[point["fen"]])
    return dict(games=len(group), points=sum(r["points"] for r in group), opponents=len({r["team"] for r in group}),
                reached=len(sight), orthodox=len(evaluated), medianCP=median(evaluated) if evaluated else None,
                meanSightEdge=mean(sight) if sight else None)

def matched(rows, cohort, side, a, b, scores):
    families = [a.split(), b.split()]
    first = next(i for i in range(3) if families[0][i]!=families[1][i])
    strata = defaultdict(lambda: [[],[]])
    for r in rows:
        path = r["own"][:3]
        if r["cohort"] == cohort and r["side"] == side and path in families:
            strata[r["team"], r["version"], r["keys"][first]][families.index(path)].append(r)
    by_team = defaultdict(list)
    for (team, version, key), (left,right) in strata.items():
        if left and right:
            def delta(fn):
                return mean(map(fn,left))-mean(map(fn,right))
            scored = [[r for r in g if r["handoff"].get(12,{}).get("fen")] for g in (left,right)]
            cp = None
            if all(scored):
                sign = 1 if side=="white" else -1
                cp = sign*(median(scores[r["handoff"][12]["fen"]] for r in scored[0])-
                           median(scores[r["handoff"][12]["fen"]] for r in scored[1]))
            by_team[team].append(dict(key=key, version=version, n=[len(left),len(right)], orthodoxN=list(map(len,scored)),
                                      pointsDelta=delta(lambda r:r["points"]), medianCPDelta=cp))
    def differences(field):
        team_deltas = {}
        for team, items in by_team.items():
            good = [x for x in items if x[field] is not None]
            if good:
                weights = [min(x["orthodoxN"] if field=="medianCPDelta" else x["n"]) for x in good]
                team_deltas[team] = float(np.average([x[field] for x in good], weights=weights))
        return team_deltas
    fog = differences("pointsDelta")
    classic = differences("medianCPDelta")
    return dict(cohort=cohort, side=side, left=a, right=b, strata=dict(by_team),
                teams=len(fog), teamFogDelta=fog, teamCPDelta=classic,
                meanFogDelta=mean(fog.values()) if fog else None, meanCPDelta=mean(classic.values()) if classic else None)

def shared_menu_values(engine, counts, depth):
    boards = {fen:chess.Board(fen) for fen in counts}
    common = sorted(set.intersection(*[set(b.legal_moves) for b in boards.values()]),key=lambda m:m.uci())
    scores = {}
    if common:
        for fen,board in boards.items():
            infos = engine.analyse(board,chess.engine.Limit(depth=depth),game=object(),root_moves=common,multipv=len(common))
            scores[fen] = {i["pv"][0].uci():max(-500,min(500,i["score"].relative.score(mate_score=10000))) for i in infos}
            assert set(scores[fen])=={m.uci() for m in common}
    return common,scores

def private_cost(rows):
    """Ask what knowing the hidden board buys at one exact fog decision."""
    groups = defaultdict(list)
    for r in rows:
        if r["cohort"] == "Greek Gift v30":
            for t in (4,5,6):
                if len(r["keys"])>=t:
                    groups[r["side"],t,r["keys"][t-1]].append(r)
    chosen = []
    for side in ("white","black"):
        for t in (4,5,6):
            options = []
            for (s,turn,key),rs in groups.items():
                if (s,turn)!=(side,t) or len(rs)<8: continue
                counts = Counter(r["views"][t-1] for r in rs)
                if None not in counts and len(counts)>=2:
                    options.append((len(rs),key,rs,counts))
            if options:
                _,key,rs,counts = min(options,key=lambda o:(-o[0],o[1]))
                chosen.append((side,t,key,rs,counts))
    out = []
    with chess.engine.SimpleEngine.popen_uci(str(ENGINE)) as engine:
        engine.configure({"Threads":1,"Hash":16})
        for side,t,key,rs,counts in chosen:
            common,by_fen = shared_menu_values(engine, counts, 11)
            if not common: continue
            expected = {m.uci():sum(counts[k]*v[m.uci()] for k,v in by_fen.items())/len(rs) for m in common}
            oracle = sum(counts[k]*max(v.values()) for k,v in by_fen.items())/len(rs)
            best = max(expected, key=expected.get)
            out.append(dict(side=side,turn=t,key=key,games=len(rs),teams=len({r["team"] for r in rs}),
                            priorOwn=rs[0]["own"][:t-1], distinctBoards=len(counts), commonMenu=len(common),
                            bestShared=best, costCP=oracle-expected[best], worlds=counts, scores=by_fen,
                            examples=[r["id"] for r in rs]))
    return out

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [record(*args) for args in games()]
    assert len(rows)==len({(r["cohort"],r["id"]) for r in rows})==708
    fens = sorted({p["fen"] for r in rows for p in r["handoff"].values() if p["fen"]})
    print(f"{len(rows)} games and {len(fens)} distinct orthodox handoff positions",flush=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        scores = {k:v for d in pool.map(engine_scores,[fens[i::4] for i in range(4)]) for k,v in d.items()}
    assert len(scores)==len(fens)
    families = defaultdict(list)
    for r in rows:
        if len(r["own"])>=3:
            families[r["cohort"],r["side"]," ".join(r["own"][:3])].append(r)
    report = dict(engine=sha256(ENGINE.read_bytes()).hexdigest(), evaluator="Stockfish 14, depth 13, cold hash, 1 thread",
                  games=len(rows), distinctFens=len(fens),
                  families=[dict(cohort=c,side=s,path=p,horizons={h:summary(group,scores,h) for h in HORIZONS})
                            for (c,s,p),group in sorted(families.items())],
                  matches=[matched(rows,c,*contrast,scores) for c in ("Greek Gift v30","book + v7") for contrast in CONTRASTS],
                  census=[dict(cohort=c,side=s,counts={h:summary([r for r in rows if (r["cohort"],r["side"])==(c,s)],scores,h)
                                                    for h in HORIZONS}) for c,s in sorted({(r["cohort"],r["side"]) for r in rows})],
                  privateCosts=private_cost(rows))
    write(OUT/"result.json",report)
    write(OUT/"positions.json",scores)
    write(OUT/"games.json",rows)

if __name__=="__main__":
    with compute_slot("fog opening families and orthodox comparisons"):
        main()

