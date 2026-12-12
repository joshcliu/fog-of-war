"""Register fresh opening blocks and freeze the faster engine's source tree."""
import hashlib
import json
from pathlib import Path
import random

import chess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v7-fresh-root-grid-2026-11-23-v1"
PLANS = ROOT/"benchmarks/plans"
TARGET = PLANS/(JOB+".json")


def fresh_openings(seed):
    used=set()
    # Include earlier nested panels and any four-ply prefix of a longer game.
    def collect(obj):
        if isinstance(obj, dict):
            for value in obj.values():
                collect(value)
        elif isinstance(obj, list):
            if len(obj)>=4 and all(isinstance(m,str) and len(m) in (4,5) for m in obj[:4]):
                used.add(tuple(obj[:4]))
            else:
                for value in obj:
                    if isinstance(value,(list,dict)):
                        collect(value)
    for path in [*PLANS.glob("*.json"),ROOT/"benchmarks/v7_belief_tail/match-200-protocol.json"]:
        if path != TARGET:
            collect(json.loads(path.read_bytes()))
    rng=random.Random(seed)
    result=[]
    while len(result)<12:
        b=chess.Board()
        line=[]
        for _ in range(4):
            actions=sorted(m.uci() for m in b.legal_moves if not b.is_capture(m) and not b.gives_check(m)
                           and b.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                           and (b.piece_type_at(m.from_square)!=chess.PAWN or 0<chess.square_file(m.from_square)<7))
            move=rng.choice(actions)
            b.push_uci(move)
            line.append(move)
        if tuple(line) not in used:
            result.append(line)
            used.add(tuple(line))
    return result


def register():
    p=json.loads((PLANS/"sketch5-v7-exact-belief-400-2026-11-23-v1.json").read_bytes())
    parent=ROOT/p["previousStudy"]
    build=json.loads((parent/"build.json").read_bytes())
    for name,h in build["sources"].items():
        p["remoteHashes"][str((parent/"sources"/name).relative_to(ROOT))]=h
    for path in (HERE/"refill.inc",HERE/"study.py",Path(__file__).resolve()):
        p["hashes"][str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    p.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_fresh_grid/study.py",
             openingSeed=3939407271,firstSeed=3939410001,probeSeed=3939457001,bootstrapSeed=3939457002,
             openings=fresh_openings(3939407271),floors=[0,8,32,64,128,256],
             question="Does adding fresh, compatible tactical roots while retaining every carried path improve the faster v7 updater against submitted v7?",
             design="144 full games. Each arm gets the same 12 fresh 4-ply openings in both colors, with matched player seeds and 180+2 clocks. Shuffle fixture order. The zero arm uses the archived fast engine from the 400-game test. Every opponent uses the frozen submitted v7 playing settings.",
             intervention="On a search with a surviving matching path and unseen compatible states, request max(ordinary refill, fresh floor), up to available boards. On a cold start preserve the ordinary minimum of 32. Same tactical sampler, tree carry, belief caps, weights and clock policy. No fresh boards fabricated when eligible supply is short.",
             interpretation="Report scores and paired opening-block bootstrap 95% intervals for score and difference vs the zero arm. Report both colors, actual added roots, construction time, search iterations, fallback and forfeits. The intervals are descriptive and unadjusted across the grid. Nominate at most one positive floor after the entire grid: at least 15/24, strictly more points than zero, actual extra boards and zero forfeits in that arm and zero control. Break ties toward fewer boards. Requires fresh confirmation before any strength claim.",
             operations="CPU-only, up to 40 disjoint four-thread lanes, subject to memory capacity; one serialized startup, per-lane isolation and per-game UCI readiness. Score every started game and preserve all failures; repeated startup forfeits or failed provenance or infrastructure hold further admissions. Raw referee boards for post-game audit only.")
    p["resources"]["maximumWorkers"]=40
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==p, "Protocol already sealed with different inputs"
    else:
        with TARGET.open("x") as f:
            json.dump(p,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
