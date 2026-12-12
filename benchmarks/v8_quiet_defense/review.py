"""Verify paired replays and grade the two preregistered risk bands."""
import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_black_defense import review
from benchmarks.v8_black_defense.study import summary
import chess
import referee


def audit(out):
    plan=review.read(out/"protocol.json")
    buf=io.StringIO()
    with redirect_stdout(buf):
        review.audit(out)
    result=json.loads(buf.getvalue())
    groups=defaultdict(list)
    exposure=defaultdict(Counter)
    for line in (out/"forks-closed.jsonl").read_text().splitlines():
        entry=json.loads(line)
        if not entry["ok"] or not entry["row"]["enrolled"]:
            continue
        r=entry["row"]
        dest=out/"forks"/str(r["index"])
        decision=review.read(dest/"choice.json")
        probe=decision["decision"]["defenseProbe"]
        assert probe["shallowDelta"]<0 and probe["risk"]<probe["panel"] and probe["panel"]<=1024
        assert 2<=probe["commonBoards"]<=probe["risk"] and 10*probe["commonBoards"]>=probe["panel"]
        assert probe["panel"]==decision["decision"]["positions"] and not decision["decision"]["overflowUpdates"]
        assert abs(max(probe["tested"].values())-probe["nativeValue"]-probe["shallowDelta"])<1e-6
        band="at least 25%" if 4*probe["commonBoards"]>=probe["panel"] else "10% to below 25%"
        start="prescribed" if decision["origin"]["opening"] else "natural"
        groups[band].append(r)
        groups[start].append(r)
        prefix=review.read(dest/"prefix.json.gz")["frames"]
        pos=referee.FowBoard()
        for frame in prefix[1:]:
            pos.push(chess.Move.from_uci(frame["move"]))
        assert pos.turn==chess.BLACK and prefix[-1]["black"][int(probe["commonSquare"])]=="?"
        for name in ("native","defense"):
            m=chess.Move.from_uci(r["moves"][name])
            assert m in referee.fow_moves(pos)
            if name=="defense":
                assert not m.promotion and not pos.is_capture(m)
            pos.push(m)
            if name=="defense":
                assert not pos.is_attacked_by(chess.BLACK,pos.king(chess.WHITE))
            danger=pos.is_attacked_by(chess.WHITE,pos.king(chess.BLACK))
            exposure[band][name]+=int(danger)
            if name=="defense":
                assert not danger
            pos.pop()
    result["strata"]={k:summary(v,plan) for k,v in groups.items()}
    result["actualExposureByBand"]=exposure
    illustration=out/"illustration/0/receipt.json"
    if illustration.exists():
        example=review.read(illustration)
        arms=[review.read(illustration.parent/(x+".json.gz")) for x in ("native","defense")]
        ply=example["privatePrefixPlies"]
        assert arms[0]["frames"][:ply+1]==arms[1]["frames"][:ply+1]
        assert arms[0]["frames"][ply+1]["clocks"]==arms[1]["frames"][ply+1]["clocks"]
        for tag,g in zip(("native","defense"),arms):
            assert g["frames"][ply+1]["move"]==example[tag] and g["outcome"]==example["outcomes"][tag]
            review.audit_frames(dict(frames=g["frames"],**g["outcome"]),800)
        result["development"]={k:example[k] for k in ("native","defense","outcomes","privatePrefixPlies","replayNative")}
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results",type=Path)
    print(json.dumps(audit(parser.parse_args().results),indent=2))
