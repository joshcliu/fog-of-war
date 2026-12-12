"""Retain all unplayed fixtures and pin a separate timed mechanics preflight."""
import hashlib
import json
from pathlib import Path
from benchmarks.v8_overnight_roots.register import ROOT,ID,WIDTH,AFTER
PLANS=ROOT/"benchmarks/plans"
WIDTH2=WIDTH[:-1]+"2"
NIGHT2=ID[:-1]+"2"
HERE=Path(__file__).resolve().parent


def pin(p,f):
    p["hashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()


def save(job,p):
    with (PLANS/(job+".json")).open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")


if __name__=="__main__":
    src=PLANS/(WIDTH+".json")
    w=json.loads(src.read_bytes())
    archived=ROOT/w["output"]
    if (archived/"match-roster.json").exists() or (archived/"match-closed.jsonl").exists():
        raise RuntimeError("Scored fixtures already exist")
    w.update(id=WIDTH2,after=AFTER,output="results/"+WIDTH2,archivedWidth=str(archived.relative_to(ROOT)),
        runner=str((HERE/"width_preflight.py").relative_to(ROOT)),privateWidthFixtures=str((HERE/"width-private-histories.json").relative_to(ROOT)),
        mechanicsAmendment="V1 stopped on its single full-bank requirement before scoring. Preserve V1 and run its original Linux executable on four fresh private histories from archived Black games 9–12 by sorted ID, using both root settings on the same observations. Run the qualification on a normal game lane and log all per-turn counters. All four free high-bank decisions per 2s setting must receive the full second; at least three of four must publish additional expansions in it. Both 1s arms, forced turns, fixed work and low bank must have zero late publications. Gate before the unchanged 800-game roster. No test of the earlier failed diagnostic seed, and no code or clock changes in either playing bot.")
    w["remoteHashes"][w["archivedWidth"]+"/brain"]=hashlib.sha256((archived/"brain").read_bytes()).hexdigest()
    for f in (src,HERE/"width_preflight.py",HERE/"width-private-histories.json",HERE/"amend.py",
              ROOT/"benchmarks/greek_gift_model/opening_book.py",ROOT/"benchmarks/opening_population/policy.py",ROOT/"benchmarks/misty_thp/launch.py"):
        pin(w,f)
    save(WIDTH2,w)
    old=PLANS/(ID+".json")
    n=json.loads(old.read_bytes())
    n.update(id=NIGHT2,after=WIDTH2,output="results/"+NIGHT2,widthStudy=w["output"],
             widthProtocol=str((PLANS/(WIDTH2+".json")).relative_to(ROOT)),
             runner=str((HERE/"independent.py").relative_to(ROOT)),
             mechanicsAmendment="The original local dispatcher lost a source-lock race and never registered this study. Keep every planned representation game and seed. A separate width confirmation depends on the corrected Linux preflight. Preserve any width execution failure explicitly and finish the scientifically independent representation study.")
    for f in (old,PLANS/(WIDTH2+".json"),HERE/"independent.py",HERE/"amend.py"):
        pin(n,f)
    save(NIGHT2,n)
