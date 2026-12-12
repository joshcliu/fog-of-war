"""Play v7 with targeted opening preparation and independently audit its forecasts."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

from benchmarks.v7_opening_clocks import branch_forecast as learned
from benchmarks.v7_opening_clocks import branch_playing as parent
from benchmarks.v7_opening_clocks import forecast_table
from benchmarks.v7_opening_clocks.build_forecast_player import build

base = parent.base
referee = parent.prior.referee
DESIGN = Path(__file__).with_name("forecast_prepare_protocol.json")
OUT = base.ROOT/"results"/base.read(DESIGN)["id"]
OPPONENTS = ("v7", "adaptive", "capture")


def verify_replay(game, limit):
    board = referee.FowBoard()
    repetitions = Counter({referee.position_key(board):1})
    assert game["frames"][0] == referee.make_frame(board,[180.,180.])
    for frame in game["frames"][1:]:
        assert referee.outcome(board,repetitions) is None
        move = board.parse_uci(frame["move"])
        assert move in referee.fow_moves(board)
        board.push(move)
        repetitions[referee.position_key(board)]+=1
        assert frame == referee.make_frame(board, frame["clocks"], frame["move"])
    end = referee.outcome(board,repetitions)
    if game.get("failedSide"):
        assert end is None and game["result"] == ("0-1" if game["failedSide"]=="white" else "1-0")
    else:
        if end is None:
            assert len(game["frames"]) == limit+1
            end = ("1/2-1/2","Move limit reached")
        assert end == (game["result"],game["reason"])


def audit(game, trace, side, arm, limit, table):
    verify_replay(game, limit)
    times = parent.prior.clocks(game, side)
    parent.prior.clocks(game, "black" if side=="white" else "white")
    assert abs(len(times)-len(trace)) <= 1 or game.get("failedSide")
    frames = game["frames"]
    labels = {keys[0][1]:label for keys,label in learned.examples(frames,side,game.get("failedSide"))}
    private = {action[1]:(action,view,raw) for action,view,raw in forecast_table.histories(frames,side)}
    grants = {}
    following = 0.
    for turn,(clock,row) in enumerate(zip(times,trace),1):
        assert row["decision"]==turn and row["move"]==clock["move"] and abs(row["bank"]-clock["bank"])<.0001
        normal = row["decisionSource"] == "search"
        assert ("followingRequest" in row) == (arm!="off" and normal)
        if arm=="off" or not normal:
            continue
        request = row["followingRequest"]
        assert abs(request-grants.get(turn-1,{}).get("deposit",0.)) < .0001
        available = max(0.,row["followingHeadroom"]-1.1*row["followingBaseLoop"]-.25)
        assert abs(row["followingUse"]-min(request,available))<.0001
        following+=row["followingUse"]
        hits = row["preparedUsed"]
        used = row["preparedUsedSeconds"]
        assert 0<=hits<=row["rootWorlds"] and used>=0
        if hits:
            previous = grants[turn-1]
            assert row["preparedFrom"]==turn-1 and hits<=previous["new"] and used<=previous["seconds"]+.0001
            assert arm=="split" or (arm=="forecast" and previous["correct"])
            previous.update(hits=hits,used=used)
        else:
            assert used==0
        if "openingDeposit" not in row:
            assert "forecastPrediction" not in row
            continue
        assert turn in (2,4,6,8) and clock["bank"]>=90 and request==0
        prediction = row.get("forecastPrediction")
        if arm=="forecast":
            action,view,raw = private[turn]
            expected = table.get("H|"+raw,table.get(forecast_table.view_key(action,view),"!"))
            assert prediction==expected and action[2]==row["move"], (game["id"],turn,expected,prediction)
        else:
            assert prediction is None
        prep = arm=="split" or (arm=="forecast" and prediction!="!")
        assert ("preparedAction" in row)==prep
        if prep:
            assert row["preparedAction"]==clock["move"]
        spent = row["openingSpend"]
        assert 0<=spent<=clock["elapsed"]+.001 and abs(row["openingDeposit"]-max(0,.60-spent))<.0001
        assert row.get("preparedSeconds",0.)<=spent+.0001
        assert spent==0 or arm in ("split","forecast")
        grants[turn]=dict(turn=turn,deposit=row["openingDeposit"],seconds=spent,new=row.get("preparedNew",0),
                          prediction=prediction,actual=labels[turn],correct=prep and prediction==labels[turn],
                          used=0.,hits=0)
    return dict(grants=list(grants.values()),following=following,missingFinal=len(times)-len(trace),
                elapsed=sum(t["elapsed"] for t in times))


def game(spec, stage, limit, table):
    seed,side,opponent,arm = spec
    gid=f"{opponent}-{seed}-{side}-{arm}"
    folder=OUT/stage/gid
    folder.mkdir(parents=True)
    low=(seed%2==0)==(side=="white")
    focal_seed = seed if low else seed+1000000
    cmd=["env","FOGITOS_BRANCH_PREPARATION="+arm,sys.executable,str(Path(base.player.__file__)),
         "--brain",str(OUT/"probe"),"--role","candidate","--engine",str(base.ENGINE),
         "--seed",str(focal_seed),"--metrics",str(folder/"focal.jsonl")]
    commands=[cmd,parent.actor(opponent,2*seed+1000000-focal_seed,folder/"opponent.jsonl")]
    names=[arm,opponent]
    if side=="black":
        commands.reverse()
        names.reverse()
    base.save(folder/"commands.json",commands)
    replay=referee.run_match(*commands,base=180,increment=2,max_plies=limit,match_id=gid,white_name=names[0],black_name=names[1])
    archive=folder/"replay.json.gz"
    with gzip.open(archive,"xt") as file:
        json.dump(replay,file)
    path=folder/"focal.jsonl"
    trace=[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    facts=audit(replay,trace,side,arm,limit,table)
    points=.5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==(side=="white"))
    row=dict(id=gid,seed=seed,side=side,opponent=opponent,arm=arm,points=points,forfeit=replay.get("failedSide"),
             reason=replay["reason"],replay=base.hash_file(archive),**facts)
    base.save(folder/"audit.json",row)
    return row


def play(stage, first, pairs, arms, limit, table):
    specs=[(first+100*i+j,s,o,a) for i,o in enumerate(OPPONENTS) for j in range(pairs) for s in base.SIDE for a in arms]
    random.Random(first).shuffle(specs)
    base.save(OUT/(stage+"-roster.json"),specs)
    rows=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks={pool.submit(game,s,stage,limit,table):s for s in specs}
        try:
            for task in as_completed(tasks):
                row=task.result()
                rows.append(row)
                with (OUT/(stage+"-closed.jsonl")).open("a") as f:
                    print(json.dumps(row),file=f)
                print(row["id"],row["points"],flush=True)
        except BaseException as exc:
            for todo in tasks:
                todo.cancel()
            base.save(OUT/(stage+"-failure.json"),dict(failed=tasks[task],error=repr(exc),closed=len(rows)))
            raise
    report={}
    for arm in arms:
        group=[r for r in rows if r["arm"]==arm]
        styles={}
        for opponent in OPPONENTS:
            rs=[r for r in group if r["opponent"]==opponent]
            gs=[g for r in rs for g in r["grants"]]
            styles[opponent]=dict(games=len(rs),points=sum(r["points"] for r in rs),opportunities=len(gs),
                abstained=sum(g["prediction"]=="!" for g in gs),matched=sum(g["correct"] for g in gs),
                spent=sum(g["seconds"] for g in gs),directSeconds=sum(g["used"] for g in gs),roots=sum(g["hits"] for g in gs),
                following=sum(r["following"] for r in rs),charged=sum(r["elapsed"] for r in rs))
        totals={k:sum(s[k] for s in styles.values()) for k in next(iter(styles.values()))}
        report[arm]=dict(styles=styles,**totals,fraction=totals["directSeconds"]/totals["spent"] if totals["spent"] else 0.)
    failures=[r["id"] for r in rows if r["forfeit"]]
    f=report["forecast"]
    if stage=="diagnostic":
        passed=(f["matched"]>=5 and sum(s["matched"]>0 for s in f["styles"].values())>=2 and
                f["fraction"]>=.30 and f["fraction"]>=report["split"]["fraction"]+.05)
    else:
        gains={k:f["styles"][k]["points"]-report["off"]["styles"][k]["points"] for k in OPPONENTS}
        passed=(f["points"]>=report["off"]["points"]+2 and f["points"]>=report["late"]["points"]+1 and
                gains["v7"]>0 and min(gains.values())>=0)
    advance=bool(passed and not failures)
    base.save(OUT/(stage+".json"),dict(games=len(rows),arms=report,forfeits=failures,advance=advance))
    return advance


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    build(OUT)
    base.save(OUT/"run-hashes.json",{p.name:base.hash_file(p) for p in
              (DESIGN,Path(__file__),Path(forecast_table.__file__),Path(learned.__file__),Path(parent.__file__))})
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(parent.SRC/"inference/benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable,FOGITOS_BRANCH_PREPARATION="off",FOGITOS_BRANCH_TABLE=str(OUT/"branches.tsv"),
                      OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    with patch.object(base,"OUT",OUT):
        base.parity()
    with (OUT/"branches.tsv").open() as f:
        table=dict(line.rstrip("\n").split("\t") for line in f)
    if play("diagnostic",2473753001,1,("split","forecast"),20,table):
        play("match",2473763001,4,("off","late","forecast"),800,table)


if __name__=="__main__":
    with base.compute_slot(OUT.name):
        main()
