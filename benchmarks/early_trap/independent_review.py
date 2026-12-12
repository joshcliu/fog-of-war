"""Verify the score seal, the rate-matched warnings, and a sample of private-world inputs."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,sha,save

def review(folder):
    p=read(folder/"protocol.json")
    seal=read(folder/"seal.json")
    summary=read(folder/"summary.json")
    events=read(ROOT/"results/local-early-trap-alternatives-2026-11-15-v1/positions.json")
    forced={(r["game"],r["ply"]) for r in events}
    validator=random.Random(121207709)
    holds=set(p["validation"])
    by_phase=defaultdict(list)
    roots=normal=crises=0
    for i,s in enumerate(seal["games"]):
        file=folder/f"private-scores/{i:03d}.json"
        assert sha(file)==seal["inputs"][s["id"]]
        if s["cohort"] not in holds:continue
        scores=read(file)
        game=read(ROOT/s["folder"]/"replay.json")
        rows={r["ply"]:r for r in map(json.loads,(ROOT/s["folder"]/"candidate.jsonl").read_text().splitlines())}
        checks={validator.choice(scores)["ply"]}
        checks.update(ply for key,ply in forced if key==s["id"])
        for r in scores:
            by_phase[s["cohort"],r["phase"]].append((s["id"],r))
            if r["ply"] not in checks:continue
            ply=r["ply"]
            side=s["side"]=="white"
            crisis=(s["id"],ply) in forced
            crises+=crisis;normal+=not crisis
            menu=set((rows[ply].get("kingGuard") or {}).get("counts") or {})
            for fen in rows[ply].get("roots") or []:
                b=FowBoard(fen)
                assert b.turn==side and observation(b,side)==game["frames"][ply][s["side"]]
                if menu: assert menu=={a.uci() for a in fow_moves(b)}
                roots+=1
    counts=Counter()
    for group,entries in by_phase.items():
        baseline=[(g,r) for g,r in entries if r["originalAlarm"]]
        targeted=sorted(entries,key=lambda x:(x[1]["score"],x[1]["tie"]),reverse=True)[:len(baseline)]
        counts["alertsPerMethod"]+=len(baseline)
        for name,items in (("original",baseline),("targeted",targeted)):
            counts[name]+=sum((g,r["ply"]) in forced for g,r in items)
    assert counts["targeted"]==sum(summary["cohorts"][c]["counts"]["matchednextForced"] for c in holds)
    assert counts["original"]==sum(summary["cohorts"][c]["counts"]["originalnextForced"] for c in holds)
    result=dict(verifiedFiles=len(seal["games"]),heldOutNormalTurnsChecked=normal,crisisTurnsChecked=crises,
                sampledRootsWithVerifiedView=roots,matchedWarnings=dict(counts),allPrivate=True)
    save(folder/"independent-review.json",result)
    print(result)

if __name__=="__main__":
    with compute_slot("independently verify held-out private roots and early warnings"):
        review(Path(sys.argv[1]))
