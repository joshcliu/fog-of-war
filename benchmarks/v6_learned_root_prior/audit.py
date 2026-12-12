"""Regrade finished games from referee frames and named seat command receipts."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import median, quantiles
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_phase_clock.replication import fixtures

def read(path):
    return json.loads(path.read_bytes())

def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def audit(out,stages):
    p=read(out/"protocol.json")
    assert sha(out/"protocol.json")==sha(ROOT/"benchmarks/plans"/(p["id"]+".json"))
    for filename,expected in (p["hashes"]|p["remoteHashes"]).items():
        assert sha(ROOT/filename)==expected,filename
    release=ROOT/"dist/fogitos-deadline-reserve-rc1.zip"
    assert sha(release)==read(ROOT/"results/arena-fogitos-v6-submission-2026-11-19/release.json")["submission"]["sourceSha256"]
    with ZipFile(release) as z:
        assert sha256(z.read("bin/brain")).hexdigest()==sha(ROOT/p["reserveBrain"])
        assert sha256(z.read("bin/stockfish14")).hexdigest()==sha(ROOT/p["stockfish"])
    assert sha(out/"brain")==read(out/"build.json")["binary"]
    assert all(sha(out/"sources"/f)==val for f,val in read(out/"build.json")["sources"].items())
    report={}
    for stage in stages:
        safety=stage=="safety"
        first=p["safetySeed"] if safety else p["firstSeed"]
        schedule=fixtures(dict(p,pairs=4 if safety else 25,firstSeed=first,arms=["control","learned"]))
        games=[];timings={"control":[],"learned":[]}
        for spec in schedule:
            dest=out/stage/spec["id"]; arena=json.loads(gzip.decompress((dest/"replay.json.gz").read_bytes()))
            clock=p["safetyClock"] if safety else p["clock"]
            audit_replay(arena,clock)
            side=spec["color"]; arm=spec["arm"]; receipt=read(dest/"receipt.json")
            assert receipt["clock"]==clock
            for color,cmd in zip(("white","black"),receipt["commands"],strict=True):
                active=(color==side and arm=="learned")
                assert f"FOW_PLACEMENT_PRIOR={int(active)}" in cmd
                assert cmd[cmd.index("--brain")+1].endswith("/"+(p["output"]+"/brain" if color==side else p["reserveBrain"]))
                assert int(cmd[cmd.index("--seed")+1])==spec[color+"Seed"] and cmd[cmd.index("--rounds")+1]=="0"
            frames=arena["frames"]
            moves=[f["move"] for f in frames[1+int(side=="black")::2]]
            trace=dest/(side+".jsonl.gz")
            records=list(map(json.loads,gzip.open(trace,"rt"))) if trace.exists() else []
            missing=max(0,len(moves)-len(records))
            assert missing<=1 and [r["move"] for r in records[:len(moves)]]==moves[:len(records)]
            rows=[r for r in records[:len(moves)] if r["decisionSource"]=="search"]
            assert all(r["priorEnabled"]==(arm=="learned") for r in rows)
            if arm=="control":
                assert all(r["priorSeconds"]==r["priorScored"]==r["priorTV"]==0 for r in rows)
            timings[arm].extend(r["priorSeconds"] for r in rows if r["priorScored"])
            victory={"1-0":"white","0-1":"black","1/2-1/2":None}[arena["result"]]
            pt=.5 if victory is None else float(victory==side)
            score=read(dest/"score.json")
            assert pt==score["points"] and score["forfeit"]==arena.get("failedSide")
            ending=None
            if len(frames)>1 and not arena.get("failedSide") and pt==0 and arena["reason"]=="King capturable":
                before,after=frames[-2:]
                final=chess.Board(None)
                for square,symbol in enumerate(after["board"]):
                    if symbol!="-":final.set_piece_at(square,chess.Piece.from_symbol(symbol))
                king=final.king(side=="white")
                attackers=sorted(final.attackers(side!="white",king))
                assert moves[-1]==after["move"] and attackers
                ending=dict(lastOwnMove=after["move"],king=chess.square_name(king),
                            attackers=[chess.square_name(s) for s in attackers],
                            allAttackersHiddenBeforeMove=all(before[side][s]=="?" for s in attackers),bank=before["clocks"][int(side=="black")],
                            lastDecisionSource=records[min(len(moves),len(records))-1]["decisionSource"] if records and not missing else None)
            games.append(dict(game=spec["id"],arm=arm,side=side,seed=spec["seed"],points=pt,plies=len(frames)-1,
                              reason=arena["reason"],forfeit=arena.get("failedSide"),missing=missing,ending=ending,
                              active=sum(r["priorTV"]>1e-9 for r in rows),searched=len(rows),
                              expired=sum(r["priorExpired"] for r in rows),
                              invalid=sum(r["priorInvalid"] for r in rows),transport=sum(r["priorTransport"] for r in rows)))
        panels={}
        for arm in ("control","learned"):
            panel=[g for g in games if g["arm"]==arm]
            vals=timings[arm]
            panels[arm]=dict(points=sum(g["points"] for g in panel), games=len(panel),
                             wdl=[sum(g["points"]==v for g in panel) for v in (1,.5,0)],
                             forfeits=sum(bool(g["forfeit"]) for g in panel),
                             counters={k:sum(g[k] for g in panel) for k in ("searched","active","expired","invalid","transport","missing")},
                             scoredMedianSeconds=median(vals) if vals else None,
                             scoredP95Seconds=quantiles(vals,n=100,method="inclusive")[94] if len(vals)>=2 else None,
                             endings=dict(Counter(g["reason"] for g in panel)))
            assert panels[arm]["points"]==read(out/(stage+"-summary.json"))["arms"][arm]["points"]
        report[stage]=dict(panels=panels, games=games)
    return report

if __name__=="__main__":
    out=ROOT/"results/sketch5-v6-learned-root-prior-2026-11-21-v1"
    stages=sys.argv[1:]
    assert stages in (["safety"],["safety","match"])
    data=audit(out,stages)
    dest=ROOT/("results/local-v6-learned-prior-"+"-".join(stages)+"-review-2026-11-21-v1.json")
    with dest.open("x") as f: json.dump(data,f,indent=2);f.write("\n")
    print(json.dumps({name:r["panels"] for name,r in data.items()},indent=2))

