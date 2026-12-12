"""Private-wire intervention replay. Reveal the actual board only after forecasts are sealed."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

import chess
from benchmarks.v7_behavioral_prior.compile_table import OUT, DESIGN, model, keys, packet
from benchmarks.v7_opening_clocks import prepared_reply_study as base
from referee import FowBoard, fow_moves, observation

TEST=model.ROOT/"results/sketch5-v7-opening-credit-field-2026-11-22-v1"
ARMS=("off","weighted")
FINGERPRINT=("choice","strategy","iterations","expansions","rootWorlds")


def order(gid):
    return sha256(("behavioral-entry-qualification-v1|"+gid).encode()).hexdigest()


def enroll():
    strata=defaultdict(list)
    for s in model.read(TEST/"match-roster.json"):
        if s["arm"]=="ordinary":
            strata[s["opponent"],s["color"]].append(s)
    assert len(strata)==6 and {o for o,_ in strata}=={"v7","v4","capture-baseline"}
    origins=[]
    for _,rows in sorted(strata.items()):
        for s in sorted(rows,key=lambda s:order(s["id"]))[:4]:
            gid=s["id"]
            path=TEST/"match"/gid/"replay.json.gz"
            frames=model.frames_at(path)
            side=s["color"]
            views,own=packet(frames,side,19)
            packets=[]
            for ply,key in sorted(keys(side,views,own).items()):
                packets.append(dict(ply=ply,keyHash=sha256(key.encode()).hexdigest(),
                    view=views[max(0,ply-1):ply+1],ack=own.get(ply-2,"-"),
                    bank=frames[ply]["clocks"][int(side=="black")]))
            assert 1<=len(packets)<=10
            dest=OUT/"decisions"/gid
            dest.mkdir(parents=True,exist_ok=True)
            model.save(dest/"wire.json",dict(id=gid,side=side,seed=s[side+"Seed"],packets=packets))
            origins.append(dict(id=gid,side=side,opponent=s["opponent"],replay=str(path.relative_to(model.ROOT)),
                                digest=model.hash_file(path),wire=model.hash_file(dest/"wire.json")))
    assert len(origins)==24 and len({r["id"] for r in origins})==24
    model.save(OUT/"roster.json",origins)
    return origins


def predict(gid):
    dest=OUT/"decisions"/gid
    case=model.read(dest/"wire.json")
    arm_rows={}
    for arm in sorted(ARMS,key=lambda a:order(gid+a)):
        variable="FOGITOS_BEHAVIORAL_TABLE"
        if arm=="weighted":
            os.environ[variable]=str(OUT/"table.tsv")
        else:
            os.environ.pop(variable,None)
        p=SimpleNamespace(brain=str(OUT/"probe"),engine=str(base.ENGINE),rounds=8,seed=case["seed"])
        worker=base.player.Worker(p,"candidate",case["side"][0])
        rows=[]
        try:
            for turn,entry in enumerate(case["packets"],1):
                end=time.monotonic()+90.
                worker.send(base.player.wire(turn,entry["ack"],"-",entry["bank"],end,entry["view"]))
                row=worker.read(end)
                assert row is not None and row["seq"]==turn and row["choice"]!="-" and not row["empty"]
                assert "entryApplied" not in row or arm=="weighted"
                rows.append({k:v for k,v in row.items() if k.startswith("entry") or k in FINGERPRINT or k=="positions"})
        finally:
            worker.close()
        arm_rows[arm]=rows
    model.save(dest/"predictions.json",arm_rows)


def grade(roster):
    summaries, decisions, limitations = [],[],[]
    for case in roster:
        dest=OUT/"decisions"/case["id"]
        wire=model.read(dest/"wire.json")
        path=model.ROOT/case["replay"]
        assert model.hash_file(path)==case["digest"] and model.hash_file(dest/"wire.json")==case["wire"]
        frames=model.frames_at(path)
        predictions=model.read(dest/"predictions.json")
        side=case["side"]
        board=FowBoard()
        grades=[]
        for ply,frame in enumerate(frames[:-1]):
            turn=ply//2
            if turn>=len(wire["packets"]):
                break
            if (side=="white")==board.turn:
                e=wire["packets"][turn]
                assert e["ply"]==ply and e["view"][-1]==observation(board,board.turn)
                native,active=[predictions[a][turn] for a in ARMS]
                legal={m.uci() for m in fow_moves(board)}
                assert native["choice"] in legal and active["choice"] in legal
                if active.get("entryApplied"):
                    masses={k:(float(a),float(b)) for k,a,b in (row.split() for row in active["entryPosterior"].splitlines())}
                    assert all(abs(sum(m[i] for m in masses.values())-1.)<1e-8 for i in range(2))
                    true=board.board_fen()
                    assert true in masses and min(masses[true])>0
                    old,new=masses[true]
                    grades.append(dict(game=case["id"],side=side,opponent=case["opponent"],ply=ply,
                        key=e["keyHash"],truth=true,nativeMass=old,blendedMass=new,gain=math.log(new/old),
                        tv=active["entryMassMoved"],native=native["choice"],weighted=active["choice"],
                        changed=native["choice"]!=active["choice"]))
            board.push(chess.Move.from_uci(frames[ply+1]["move"]))
        decisions.extend(grades)
        summaries.append(dict(id=case["id"],side=side,opponent=case["opponent"],n=len(grades),
            gain=mean(r["gain"] for r in grades) if grades else None,changes=sum(r["changed"] for r in grades)))
    applied=[r for r in summaries if r["n"]]
    total_gain=mean(r["gain"] for r in applied) if applied else None
    changed=sum(r["changes"] for r in applied)
    if len(decisions)<12 or len(applied)<8: limitations.append("too few applied decisions or games")
    if len({r["side"] for r in applied})<2 or len({r["opponent"] for r in applied})<2: limitations.append("concentrated exposure")
    if changed<3 or sum(r["changes"]>0 for r in applied)<2: limitations.append("too few changed recommendations")
    if total_gain is None or total_gain<=0: limitations.append("actual placement log score did not improve")
    groups={}
    for r in summaries:
        k=r["opponent"]+"/"+r["side"]
        entry=groups.setdefault(k,dict(games=0,appliedGames=0,turns=0,changes=0))
        entry["games"]+=1; entry["appliedGames"]+=bool(r["n"]); entry["turns"]+=r["n"]; entry["changes"]+=r["changes"]
    result=dict(status="complete",qualifies=not limitations,limitations=limitations,games=len(roster),appliedGames=len(applied),
        applied=len(decisions),turns=sum(len(model.read(OUT/"decisions"/r["id"]/"wire.json")["packets"]) for r in roster),
        keys=len({r["key"] for r in decisions}),changes=changed,gameMeanLogGain=total_gain,groups=groups,
        details=decisions,gameScores=summaries,protocol=model.hash_file(DESIGN),seal=model.hash_file(OUT/"sealed.json"))
    model.save(OUT/"result.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("details","gameScores")},indent=2),flush=True)


def main():
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
        FOW_PRIOR_SCRIPT=str(OUT/"inference/benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=sys.executable,
        FOGITOS_BEHAVIORAL_DETAIL="1",OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1")
    os.environ.pop("FOGITOS_BEHAVIORAL_TABLE",None)
    with patch.object(base,"OUT",OUT):
        base.parity()
    roster=enroll()
    def run(r):
        if (OUT/"decisions"/r["id"]/"predictions.json").is_file():
            return
        subprocess.run([sys.executable,"-m","benchmarks.v7_behavioral_prior.qualify",r["id"]],check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,roster))
    model.save(OUT/"sealed.json",{r["id"]:model.hash_file(OUT/"decisions"/r["id"]/"predictions.json") for r in roster})
    grade(roster)


if __name__=="__main__":
    if len(sys.argv)>1:
        predict(sys.argv[1])
    else:
        with model.compute_slot("Measure behavioral entry forecasts and paired v7 actions"):
            main()
