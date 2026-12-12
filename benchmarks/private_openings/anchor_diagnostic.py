"""Test the frozen prior on release decisions where search actually ran."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.private_openings.study import decisions
from benchmarks.private_openings.search_anchor import choose
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-search-anchored-opening-2026-11-14-v1.json"


def main():
    plan=read(PLAN)
    table=read(ROOT/plan["table"])
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    events=[]
    candidates=0
    folders=sorted((ROOT/plan["archive"]).glob("population-*/game"))
    assert len(folders)==72
    for d in folders:
        replay=read(d/"replay.json")
        rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        seat="white" if min(rows)==0 else "black"
        for ply,key,legal,move,*_ in decisions(replay["frames"],seat):
            row=rows[ply]
            assert row["move"]==move
            entry=table.get(key)
            if not entry:
                continue
            candidates+=1
            guard=row["kingGuard"]
            selected=choose(entry,move,legal,guard,row["digest"],row["endpoint"],row["source"],row["searchInterrupted"],row["error"])
            if selected!=move:
                assert selected in legal and guard["counts"][selected][1]<=guard["counts"][move][1]
                events.append(dict(game=replay["id"],ply=ply,original=move,selected=selected,
                               values=[guard["values"][m] for m in (move,selected)],risk=[guard["counts"][m] for m in (move,selected)],
                               consensus=entry["probability"]))
    games=len({e["game"] for e in events})
    result=dict(games=len(folders),opportunities=candidates, affectedGames=games, changes=len(events),
                changesByPly=Counter(e["ply"] for e in events),passed=games>=8 and any(e["ply"]>0 for e in events),
                policySha=sha(ROOT/"benchmarks/private_openings/search_anchor.py"), tableSha=sha(ROOT/plan["table"]),
                protocolSha=sha(PLAN), testSourceSha=sha(Path(__file__)))
    save(out/"changes.json",events)
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("completed-search opening prior activation panel"):
        main()
