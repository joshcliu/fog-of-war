"""Measure posterior calibration and sealed private action choices on separate match cohorts."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.reply_frequency.policy import choose, forecast, infer
from benchmarks.reply_frequency.propensity import MoveFeatures, ReplyRates
from benchmarks.reply_frequency.study import audit, digest

PLAN = ROOT / "benchmarks/plans/local-reply-propensity-2026-11-14-v1.json"


def fit_chunk(paths):
    observed = Counter()
    expected = Counter()
    for path in paths:
        frames = read(path)["frames"]
        board = FowBoard()
        for ply, (a, b) in enumerate(zip(frames[:48], frames[1:49])):
            view = a["white" if board.turn else "black"]
            assert observation(board, board.turn) == view
            features = MoveFeatures(board.turn, ply, view)
            menu = fow_moves(board)
            played = board.parse_uci(b["move"])
            assert played in menu
            part = 1 / len(menu)
            for move in menu:
                for key in features.keys(move):
                    expected[key] += part
                    observed[key] += (move == played)
            board.push(played)
    return observed, expected


def scan(job):
    folder, output = map(Path, job)
    table = ReplyRates(read(output/"model.json"))
    summary = read(folder/"summary.json")
    rep = read(folder/"replay.json")
    side = summary["color"]
    path = folder/"candidate.jsonl"
    files = ["summary.json","replay.json"] + (["candidate.jsonl"] if path.exists() else [])
    pins = {n:sha(folder/n) for n in files}
    if summary["failure"]:
        return [], {"forfeit":1}, pins
    rows = [r for line in path.read_text().splitlines() if (r:=json.loads(line))["ply"] <= 48]
    views = [f[side] for f in rep["frames"][:49]]
    selections = []
    counts = Counter()
    for i, (prev, row) in enumerate(zip(rows, rows[1:])):
        ply = row["ply"]
        counts["transitions"] += 1
        belief = infer(table, prev, row, views[ply-2:ply+1])
        if not belief:
            continue
        counts["eligible"] += 1
        boards, weights = belief
        picked = choose(row, boards, weights)
        if picked:
            counts["consideredChanges"] += 1
        history = digest([side, *views[:ply+1], *(r["move"] for r in rows[:i+1])])
        selections.append(dict(game=summary["id"], opponent=summary["opponent"], side=side, ply=ply,
             history=history, belief=list(zip(row["roots"],weights,strict=True)),
             **(picked or dict(primary=row["move"], alternative=row["move"]))))
    return selections, counts, pins


def public_score(paths_model):
    paths, model_path = paths_model
    table = ReplyRates(read(model_path))
    gain = 0.
    n = 0
    for path in paths:
        frames = read(path)["frames"]
        board = FowBoard()
        for ply,(a,b) in enumerate(zip(frames[:48],frames[1:49])):
            view=a["white" if board.turn else "black"]
            menu=[m.uci() for m in fow_moves(board)]
            k=f"{int(board.turn)}:{ply}:{view}"
            p=forecast(table.get(k),menu)[b["move"]]
            gain+=math.log(p*len(menu))
            n+=1
            board.push_uci(b["move"])
    return gain,n


def score_beliefs(choices, paths, dev):
    by_history=defaultdict(list)
    absent=excluded=0
    for game, rows in choices.items():
        board=FowBoard()
        turns={r["ply"]:r for r in rows}
        for frame in read(paths[game]/"replay.json")["frames"]:
            if frame["ply"]:
                board.push_uci(frame["move"])
            r=turns.get(frame["ply"])
            if r is None:
                continue
            if r["history"] == dev:
                excluded+=1
                continue
            matching=[w for fen,w in r["belief"] if position_key(FowBoard(fen))==position_key(board)]
            if not matching:
                absent+=1
                continue
            assert len(matching)==1
            by_history[r["history"]].append(math.log(matching[0]*len(r["belief"])))
    return dict(histories=len(by_history), occurrences=sum(map(len,by_history.values())),
                actualBoardAbsent=absent, developmentExcluded=excluded,
                meanGainByHistory=fmean(fmean(v) for v in by_history.values()) if by_history else None)


def run():
    plan=read(PLAN)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    split=read(ROOT/plan["fitSplit"])
    assert sha(ROOT/plan["fitSplit"])==plan["fitSplitSha"]
    records={}
    archives=read(ROOT/"benchmarks/plans/local-reply-frequency-2026-11-14-v1.json")["manifests"]
    for p in archives:
        d=read(ROOT/p)
        assert d["bothTop20"] and d["activeVersionsOnly"]
        records.update({r["id"]:r for r in d["games"]})
    def paths(ids):
        result=[]
        for i in ids:
            p=ROOT/records[i]["path"]
            assert sha(p)==records[i]["sha256"]
            result.append(p)
        return result
    train,test=paths(split["train"]),paths(split["test"])
    with ProcessPoolExecutor(max_workers=4) as workers:
        observed,expected=Counter(),Counter()
        for o,e in workers.map(fit_chunk,[train[i::4] for i in range(4)]):
            observed.update(o)
            expected.update(e)
        model={k:[observed[k],v] for k,v in sorted(expected.items())}
        save(out/"model.json",model)
        print("model frozen",len(model),flush=True)
        scores=list(workers.map(public_score,[(test[i::4],out/"model.json") for i in range(4)]))
        public=sum(a for a,n in scores)/sum(n for a,n in scores)
        folders=[f for arch in plan["cohorts"] for f in sorted((ROOT/arch).glob("population-*/game"))]
        assert len(folders)==216 and len({f.parent.name for f in folders})==216
        by_game={}
        lookup={f.parent.name:f for f in folders}
        groups=Counter()
        pins={}
        for f,(rows,coverage,hashes) in zip(folders,workers.map(scan,[(f,out) for f in folders]),strict=True):
            by_game[f.parent.name]=rows
            groups.update(coverage)
            pins[str(f.relative_to(ROOT))]=hashes
    devcases,_,_=scan((ROOT/plan["development"],out))
    dev_id=read(ROOT/"results/local-reply-frequency-2026-11-14-v1/result.json")["developmentHistory"]
    development=next((r for r in devcases if r["history"]==dev_id),None)
    save(out/"development.json",development)
    save(out/"private-choices.json",by_game)
    save(out/"input-pins.json",pins)
    all_rows=[r for rows in by_game.values() for r in rows]
    mechanism=audit(all_rows,lookup,dev_id)
    calibration=score_beliefs(by_game,lookup,dev_id)
    win=mechanism["counts"]
    passed=bool(mechanism["uniqueSwitchedHistories"]>=8 and len(mechanism["opponents"])>=2
                and win["rescue"]>win["harm"] and mechanism["netPerHistory"]>0 and calibration["meanGainByHistory"]>0)
    for folder,hs in pins.items():
        assert all(sha(ROOT/folder/f)==h for f,h in hs.items())
    result=dict(validationGames=len(folders),flow=groups,trainGames=len(train),testGames=len(test),
                descriptivePublicMoves=sum(n for _,n in scores),publicLogGain=public,calibration=calibration,
                developmentMove=development and development["alternative"],mechanism=mechanism,passed=passed,
                sha256={str(p.relative_to(ROOT)):sha(p) for p in (PLAN,Path(__file__),Path(__file__).with_name("propensity.py"),
                        Path(__file__).with_name("policy.py"),Path(__file__).with_name("study.py"),out/"model.json",out/"private-choices.json")})
    save(out/"result.json",result)
    print(groups,mechanism["counts"],calibration,passed,flush=True)


if __name__=="__main__":
    with compute_slot("shared opponent move propensity on historical private traces"):
        run()
