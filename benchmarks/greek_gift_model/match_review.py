"""Independently count matched terminal scores and book exposure from checked replays."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import OUT, compute_slot, read, save


def analyze(study):
    manifest=read(study/"match-roster.json")
    assert len(manifest)==len({r["id"] for r in manifest})==96
    pairs=defaultdict(dict)
    missing_terminal_rows=[]
    reports=defaultdict(lambda:dict(games=0,points=0,coveredAfterFirst=0,allAfterFirst=0,forfeits=0,centralLine=0))
    for spec in manifest:
        dest=study/"match"/spec["id"]
        with gzip.open(dest/"replay.json.gz","rt") as f:
            replay=json.load(f)
        frames=replay["frames"]
        arm,cont=spec["arm"],spec["continuation"]
        assert replay["white"]=="Fogitos v7 "+arm and replay["black"].endswith(cont+" continuation")
        assert read(dest/"spec.json")==spec
        with gzip.open(dest/"black.jsonl.gz","rt") as f:
            black=[json.loads(line) for line in f]
        moves=[fr["move"] for fr in frames[2::2]]
        with gzip.open(dest/"white.jsonl.gz","rt") as f:
            white=[json.loads(line) for line in f]
        for seat,actions,trace in (("black",moves,black),("white",[fr["move"] for fr in frames[1::2]],white)):
            assert [r["move"] for r in trace]==actions[:len(trace)]
            if len(actions)!=len(trace):
                # The wrapper sends its move before flushing the diagnostic row.
                # Count the referee's outcome and require a complete opening trace.
                assert len(actions)==len(trace)+1 and len(trace)>=6
                missing_terminal_rows.append({"id":spec["id"],"seat":seat,"decision":len(actions),"move":actions[-1]})
        logged=[r for r in black[:len(moves)] if 2<=r["decision"]<=6]
        score={"1-0":1,"0-1":0,"1/2-1/2":.5}[replay["result"]]
        covered=sum(r["bookApplied"] for r in logged)
        cell=reports[(arm,cont)]
        cell["games"]+=1
        cell["points"]+=score
        cell["forfeits"]+=bool(replay.get("failedSide"))
        reasons=cell.setdefault("endReasons",{})
        reasons[replay["reason"]]=reasons.get(replay["reason"],0)+1
        cell["coveredAfterFirst"]+=covered
        cell["allAfterFirst"]+=min(5,max(0,len(moves)-1))
        cell["centralLine"]+=int([r["move"] for r in frames[1:4:2]]==["e2e4","d2d4"])
        pairs[(spec["seed"],cont)][arm]=dict(score=score,afterFirst=covered,opening=moves[0] if moves else None,
            whiteSeed=spec["whiteSeed"],blackSeed=spec["blackSeed"],forfeit=replay.get("failedSide"))
    published=read(study/"result.json")["match"]
    for (arm,cont),cell in reports.items():
        original=published["scores"][cont+"-"+arm]
        assert (cell["games"],cell["points"],cell["forfeits"])==(original["games"],original["points"],original["forfeits"])
        assert abs(cell["coveredAfterFirst"]/cell["games"]-original["meanBookTurnsAfterFirst"])<1e-12
    by_reply=defaultdict(lambda:dict(pairs=0,center=0,control=0))
    changed=Counter()
    same_first={}
    for (seed,cont),group in pairs.items():
        c,n=group["center"],group["control"]
        assert c["whiteSeed"]==n["whiteSeed"] and c["blackSeed"]==n["blackSeed"]
        changed["improved" if c["score"]>n["score"] else "worsened" if c["score"]<n["score"] else "equal"]+=1
        if c["opening"]!=n["opening"] or c["opening"] is None:
            changed["unmatchedFirstReply"]+=1
            continue
        assert same_first.setdefault(seed,c["opening"])==c["opening"]
        by=by_reply[c["opening"]]
        by["pairs"]+=1;by["center"]+=c["score"];by["control"]+=n["score"]
    assert len(pairs)==48
    report=dict(byArm={a+"-"+c:s for (a,c),s in reports.items()},pairedOutcomes=dict(changed),
                missingFinalSeatTraceRows=missing_terminal_rows,
                byFirstBlackReply=dict(by_reply),pairedGain=published["pairedGain"],
                seedPairedInterval=published["interval"],credibleBookExposure=published["credibleBookExposure"],
                advanceToField=published["advanceToField"])
    save(OUT/"matched-game-audit.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("Verify the matched v7 opening study against its 96 final replays"):
        analyze(ROOT/"results/sketch5-v7-greek-opening-response-2026-11-21-v2")
