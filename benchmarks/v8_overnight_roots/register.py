"""Freeze fresh opening blocks and the original width study before launching."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_fresh_grid import register as openings

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
ID="sketch5-v8-overnight-root-representation-2026-11-25-v1"
AFTER="sketch5-v8-sighting-both-seats-2026-11-25-v2"
WIDTH="sketch5-v8-root-width-time-800-2026-11-25-v1"
TARGET=openings.PLANS/(ID+".json")


def register():
    if TARGET.exists():
        raise FileExistsError(TARGET)
    src=openings.PLANS/(WIDTH+".json")
    parent=json.loads(src.read_bytes())
    p={k:parent[k] for k in ("release","frozenExperiment","stockfish","modelPython","reserveBrain",
        "resources","previousStudy","hashes","remoteHashes","clock","opponents","readinessAttempts",
        "startupFailureHold","operations","variants")}
    for f in (src,HERE/"register.py",HERE/"study.py",HERE/"build.py",HERE/"profiles.inc",
              ROOT/"benchmarks/greek_gift_model/opening_book.py",ROOT/"benchmarks/opening_population/policy.py",
              ROOT/"benchmarks/misty_thp/launch.py"):
        p["hashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    lines=[]
    with patch.object(openings,"TARGET",TARGET):
        batch=0
        while len(lines)<375:
            for line in openings.fresh_openings(845000013+batch):
                if line not in lines:
                    lines.append(line)
            batch+=1
    def mixed(part):
        return [start for line in part for start in ([],line)]
    p.update(id=ID,after=AFTER,output="results/"+ID,runner="benchmarks/v8_overnight_roots/study.py",
        widthProtocol=str(src.relative_to(ROOT)),widthStudy=parent["output"],widthTieOrder=["wide1","wide2","extra1","extra2"],
        openingSeed=845000013,firstSeeds={"match":846100001,"representation-confirm":847100001,"width-confirm":848100001},
        probeSeed=849100003,bootstrapSeed=849100009,panels={"match":mixed(lines[:75]),
        "representation-confirm":mixed(lines[75:175]),"width-confirm":lines[175:375]},
        question="Does counting distinct carried boards or choosing fresh boards by their different tactical move valuations buy stronger play against submitted v7?",
        design="Five arms, 150 new two-color blocks each, 75 from move one and 75 distinct prescribed four-ply openings. Score all 1500 games. Every arm faces identical frozen v7, seeds and 180+2 clocks. Faster exact belief, ordinary 1s search window, original tactical sampler and all carried search paths in every arm. Four-thread disjoint lanes under host memory admission. Natural starts vary seed; each opening/seed block is the unit of resampling.",
        arms={"native64":"Ordinary v7 construction targeting 64 on-history paths.","wide256":"Ordinary v7 construction targeting 256 on-history paths.",
              "distinct256":"Target 256 distinct on-history boards. Keep every duplicate carried path but charge each distinct board only once against the refill target.",
              "random64":"Scout as wide256. When more than 64 fresh boards share the legal menu retain the first and 63 mass-weighted random representatives.",
              "profiles64":"Same scouts and 64 retained fresh boards as random64. Select additional representatives to cover the largest mass-weighted discrepancy in legal moves' leaf values relative to that board's best move."},
        projection="Project only fresh boards. Both compressed arms credit each discarded board's native sampling mass to its nearest kept profile, using the maximum discrepancy over the shared move menu. A separate 100ms soft cap within the hard deadline or incompatible menus keeps all scouts. Record coverage, actually retained boards, profile error, construction time, expansions and chosen-move reply coverage. All inputs are from private-history-compatible roots.",
        qualification="Freeze and run compiler provenance, default-off parity against frozen v7 in both colors, archived private-history mechanics, lane isolation and UCI startup checks. Halt and retain failures on infrastructure/audit errors. In an otherwise completed panel a playing forfeit counts and prevents representation nomination.",
        selection="At most one new arm qualifies: 180/300 or more, opening-block bootstrap lower bound above .50, zero forfeits across the five arms, and its mechanism observed. Distinct must outscore wide256. Profiles must outscore random64, native64 and wide256. Rank by points; ties prefer distinct. Use 10000 two-color block bootstrap draws; comparisons are descriptive until independent confirmation.",
        confirmations="One fresh 400-game confirmation on the same mixed start distribution for the selected representation. Separately, if the original 800-game width/time panel qualified any arm, replay its result audit and freeze its highest scoring qualified arm (ties in widthTieOrder). Test its original Linux executable unchanged on 200 new four-ply openings in both colors. Each confirmation needs 240/400, lower paired interval above .50, and zero forfeits for a checkpoint manifest. Report both seats and every comparison, never pool stages or submit automatically.")
    with TARGET.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")
    print(TARGET)


if __name__=="__main__":
    register()
