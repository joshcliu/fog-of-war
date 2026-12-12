"""Audit replay clocks, private trigger, frozen artifacts, and the new state's visibility."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.d4_knight_study import matches, read, score, shared, trigger
from benchmarks.greek_gift_model.qualify_opening import OUT, save


def geometry(plan):
    ref=matches.referee
    board=ref.FowBoard()
    board.push_uci("d2d4")
    common=ref.observation(board,True)
    cases=[]
    for move in ref.fow_moves(board):
        board.push(move)
        if ref.observation(board,True)==common:
            black_view=ref.observation(board,False)
            outcomes={}
            for response in ("b1c3","c2c4"):
                board.push_uci(response)
                outcomes[response]=dict(white=ref.observation(board,True),
                    blackViewUnchanged=black_view==ref.observation(board,False))
                board.pop()
            cases.append(dict(black=move.uci(),enrolled=move.uci() in plan["replies"],answers=outcomes))
        board.pop()
    summary={}
    for scope,selected in (("all",cases),("enrolled",[c for c in cases if c["enrolled"]])):
        summary[scope]={}
        for response in ("b1c3","c2c4"):
            answers=[c["answers"][response] for c in selected]
            sizes=Counter(a["white"] for a in answers)
            summary[scope][response]=dict(whitePartition=sorted(sizes.values()),blackViewUnchanged=sum(a["blackViewUnchanged"] for a in answers))
    return dict(summary=summary,cases=cases)


def check_stage(p,stage):
    folder=ROOT/p["output"]
    ref=matches.referee
    rows=[]
    for spec in read(folder/(stage+"-roster.json")):
        base=folder/stage/spec["id"]
        row=read(base/"audited.json")
        with gzip.open(base/"replay.json.gz","rt") as f:
            game=json.load(f)
        assert row["id"]==spec["id"] and row["forfeit"]==game.get("failedSide")
        assert row["points"]=={"1-0":1,"0-1":0,"1/2-1/2":.5}[game["result"]]
        expected=p["clock"] if stage=="match" else p["safetyClock"]
        assert game["timeControl"]==dict(baseSeconds=expected[0],incrementSeconds=expected[1])
        frames=game["frames"]
        # Verify the private views used by the trigger against the referee.
        board=ref.FowBoard()
        for frame in frames[:4]:
            if frame["ply"]:
                board.push_uci(frame["move"])
            assert all(frame[side]==ref.observation(board,side=="white") for side in ("white","black"))
        if len(frames)>=4:
            assert frames[1]["move"]=="d2d4" and frames[2]["move"]==spec["reply"]
            assert trigger("w",2,frames[1]["move"],[frames[1]["white"],frames[2]["white"]])
            assert row["second"]==frames[3]["move"]
        for index,side in enumerate(("white","black")):
            log=base/(side+".jsonl.gz")
            if not log.exists():
                assert row["forfeit"]
                continue
            with gzip.open(log,"rt") as f:
                records=[json.loads(line) for line in f]
            moves=frames[index+1::2]
            assert len(moves)-1<=len(records)<=len(moves)+bool(row["forfeit"]==side)
            for turn,(record,frame) in enumerate(zip(records,moves)):
                assert record["move"]==frame["move"]
                bank=record.get("bank",record.get("inputClockSeconds"))
                assert abs(bank-frames[frame["ply"]-1]["clocks"][index])<.0001
                if side=="white" and turn==1:
                    assert record["knightEligible"]
                    assert frame["move"]==("b1c3" if spec["arm"]=="knight" else record["nativeRecommendation"])
                if side=="black" and turn==0:
                    assert frame["move"]==spec["reply"] and record["nativeBlack"]
        rows.append(row)
    by_id={r["id"]:r for r in rows}
    with (folder/(stage+"-closed.jsonl")).open() as f:
        published=[json.loads(line)["row"]["id"] for line in f]
    assert len(published)==len(set(published))==len(rows) and set(published)==set(by_id)
    result=score([by_id[i] for i in published])
    assert result==read(folder/(stage+"-summary.json"))
    return result


if __name__=="__main__":
    from benchmarks.greek_gift_model.qualify_opening import HERE
    protocol=read(HERE/"d4_knight_protocol.json")
    plan=read(ROOT/"benchmarks/plans"/(protocol["id"]+".json"))
    with compute_slot("Independently audit what the opening actions reveal and any complete game stage"):
        save(OUT/"d4-knight-private-geometry.json",geometry(plan))
        for stage in sys.argv[1:]:
            assert stage in ("safety","match")
            result=check_stage(plan,stage)
            save(OUT/("d4-knight-"+stage+"-audit.json"),dict(checked=stage,scores=result,
                execution=shared.sha(ROOT/plan["output"]/"protocol.json")))
            print(stage,result)
