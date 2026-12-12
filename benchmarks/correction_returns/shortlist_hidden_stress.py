"""Check the two moves already sealed by the public shortlist on compatible hidden replies."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.survival_hidden_moves import analyze
from benchmarks.submission_composition.study import read,save,sha

if __name__=="__main__":
    with compute_slot("verify decision sensitivity on model-suggested private pairs"):
        cfg=read(ROOT/"benchmarks/plans/local-search-public-shortlist-2026-11-14-v1.json")
        menu=ROOT/cfg["output"]
        pins=read(menu/"input-pins.json")
        assert sha(menu/"parents.json")==read(menu/"result.json")["parentsSha"]
        folders={Path(f).parent.name:f for f in read(ROOT/cfg["input"])["gameFolders"]}
        counts=Counter()
        rows=[]
        for p in read(menu/"parents.json"):
            row=dict(p,folder=folders[p["game"]],group="historical-development")
            r=analyze(row,pins)
            counts["parents"]+=1
            counts["distinctSuccessorsSummed"]+=r["distinctPositions"]
            counts["ambiguousLastMove"]+=int(r["distinctPositions"]>1)
            counts[r["category"]]+=1
            for i,move in enumerate(("original","proposed")):
                counts[move+"ActualImmediateLoss"]+=int(r["worlds"][0]["firstStep"][i]=="loss")
                counts[move+"AnyCompatibleImmediateLoss"]+=int(any(z["firstStep"][i]=="loss" for z in r["worlds"]))
            rows.append(r)
        save(ROOT/"results/public-shortlist-hidden-stress-2026-11-14.json",
             dict(counts=counts,parents=rows,parentsSha=sha(menu/"parents.json"),codeSha=sha(Path(__file__)),
                  stressSha=sha(ROOT/"benchmarks/correction_returns/survival_hidden_moves.py"),
                  limits="Archival worlds are constructed by changing only the last hidden move, with private transcript and legal menu fixed. Counts are not posterior weights; no deadline, thresholds, or selectors changed."))
        print(dict(counts))
