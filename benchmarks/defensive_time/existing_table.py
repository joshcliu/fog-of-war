"""Post-hoc control: would reading the already completed risk table suffice?"""
from collections import Counter
from pathlib import Path
import sys
import json
import math

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.defensive_time.review import label
from benchmarks.submission_composition.study import read,save


def run(out):
    p=read(out/"protocol.json")
    tally=Counter()
    examples=[]
    for cohort in p["cohorts"]:
        folder=ROOT/"results"/cohort
        for item in read(folder/"protocol.json")["games"]:
            if item["stage"]!="population":
                continue
            test=read(out/(item["id"]+".json"))
            cases={c["ply"]:c for c in test["cases"] if c["status"]=="measured"}
            if not cases:
                continue
            folder_game=folder/item["id"]/"game"
            raw={r["ply"]:r for r in map(json.loads,(folder_game/"candidate.jsonl").read_text().splitlines())}
            frames=read(folder_game/"replay.json")["frames"]
            board=FowBoard()
            for ply,frame in enumerate(frames[:-1]):
                move=frames[ply+1]["move"]
                if ply in cases:
                    c=cases[ply]
                    g=raw[ply]["kingGuard"]
                    counts,values=g["counts"],g["values"]
                    maximum=max(v for v in values.values() if math.isfinite(v))
                    options={move}|{a for a,v in values.items() if math.isfinite(v) and maximum-v<=.2
                                    and counts[a][0]==g["worlds"]}
                    preferred=min(options,key=lambda a:(counts[a][1],a!=move,-values.get(a,-math.inf),a))
                    # Same three-world validation margin expressed as a fraction,
                    # scaled to the original table. No additional boards are used.
                    if (counts[move][1]-counts[preferred][1])*c["validationWorlds"] < 3*g["worlds"]:
                        preferred=move
                    uniform=c["arms"]["uniformAll"]["move"]
                    view=frame[item["color"]]
                    native=bool(label(board,move,view)["attackers"])
                    old=bool(label(board,preferred,view)["attackers"])
                    new=bool(label(board,uniform,view)["attackers"])
                    tally["measured"]+=1
                    tally["sameMoveAsRescan"]+=preferred==uniform
                    tally["oldSwitches"]+=preferred!=move
                    tally["oldPrevented"]+=native and not old
                    tally["oldIntroduced"]+=old and not native
                    tally["rescanExclusivelyPrevented"]+=old and not new
                    tally["rescanExclusivelyIntroduced"]+=new and not old
                    if native and not new:
                        examples.append(dict(game=item["id"],ply=ply,original=move,old=preferred,new=uniform,
                                             nativeCount=counts[move],alternativeCount=counts[uniform],oldExposed=old))
                board.push_uci(move)
    save(out/"existing-table-control.json",dict(postHoc=True,summary=tally,savedPositions=examples))
    print(dict(tally))


if __name__=="__main__":
    with compute_slot("read existing risk table as a post-hoc control"):
        run(Path(sys.argv[1]))
