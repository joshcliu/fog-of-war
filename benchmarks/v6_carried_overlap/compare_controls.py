"""Compare independently rebuilt disabled arms at the exact paired decision keys."""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_carried_overlap.study import CHECKS
from benchmarks.compute_slot import compute_slot

def arm(folder,mode):
    by_turn={}
    for stream in folder.glob("stream-*/"):
        for line in (stream/f"mode-{mode}.jsonl").read_text().splitlines():
            row=json.loads(line)
            by_turn[(stream.name,row["turn"])]=row
    return by_turn

def diff(x,y):
    return [f for f in CHECKS if x[f]!=y[f]]

def comparison(before,after):
    first=arm(before,0); serial=arm(after,0); overlap=arm(after,1)
    assert first.keys()==serial.keys()==overlap.keys() and len(serial)==115
    cross=Counter(); paired=Counter(); affected=[]
    for key,a in serial.items():
        b=overlap[key];old=first[key]
        between=diff(a,old);within=diff(a,b)
        cross.update(between);paired.update(within)
        if within:
            affected.append(dict(stream=key[0],turn=key[1],fields=within,disabledRebuildDifference=between,
                overlapAgreesWithEarlierDisabled=not diff(b,old),move=a["choice"],overlapMove=b["choice"]))
    return dict(n=len(serial),betweenDisabledFields=dict(cross),repairedPairedFields=dict(paired),affected=affected)

if __name__=="__main__":
    with compute_slot("Contrast rebuilt serial controls with repaired paired trials"):
        result=comparison(Path(sys.argv[1]),Path(sys.argv[2]))
        with Path(sys.argv[3]).open("x") as f:json.dump(result,f,indent=2);f.write("\n")
        print(result["betweenDisabledFields"],result["repairedPairedFields"])

