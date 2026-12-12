"""Freeze 100 distinct new four-ply openings before playing the 200-game duel."""
import json
import random
from hashlib import sha256
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
STUDY = "sketch5-v7-exact-belief-200-2026-11-23-v1"


def register():
    plans = ROOT / "benchmarks/plans"
    base = json.loads((plans/"sketch5-v7-obscuro-response-field-2026-11-23-v1.json").read_bytes())
    p = {k:base[k] for k in ("release","frozenExperiment","stockfish","modelPython","reserveBrain","resources","hashes","remoteHashes")}
    p["hashes"].update(json.loads((HERE/"fork-protocol.json").read_bytes())["hashes"])
    for path in (HERE/"head_to_head.py", Path(__file__).resolve()):
        p["hashes"][str(path.relative_to(ROOT))] = sha256(path.read_bytes()).hexdigest()
    for pins in (p["hashes"],p["remoteHashes"]):
        if "scripts/remote_compute.py" in pins:
            pins["scripts/remote_compute.py"]=sha256((ROOT/"scripts/remote_compute.py").read_bytes()).hexdigest()
    seen = set()
    for path in plans.glob("*.json"):
        if STUDY in path.name:
            continue
        record = json.loads(path.read_bytes())
        if isinstance(record,dict):
            for name in ("openings","safetyOpenings"):
                group=record.get(name)
                if isinstance(group,list):
                    seen.update(tuple(x[:4]) for x in group if isinstance(x,list) and all(isinstance(t,str) for t in x))
    rng = random.Random(3210309167)
    openings = []
    while len(openings)<100:
        b=chess.Board()
        line=[]
        for _ in range(4):
            actions=sorted(m.uci() for m in b.legal_moves if not b.is_capture(m) and not b.gives_check(m) and
                           b.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP) and
                           (b.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            move=rng.choice(actions)
            b.push_uci(move)
            line.append(move)
        if tuple(line) not in seen:
            seen.add(tuple(line))
            openings.append(line)
    qualification="results/sketch5-v7-exact-belief-engine-forks-2026-11-23-v1/result.json"
    p["remoteHashes"][qualification]=sha256((ROOT/qualification).read_bytes()).hexdigest()
    p.update(id=STUDY,output="results/"+STUDY,qualification=qualification,firstSeed=3210300001,probeSeed=3210295412,
             bootstrapSeed=3210313431,clock=[180,2],openings=openings,opponents=["v7"],
             question="Does replacing only the belief updater improve submitted v7 in a head-to-head match?",
             interpretation="Exactly 100 fresh four-ply opening pairs. Each engine plays each color once. Clock 180+2 including prefix work. All outcomes and forfeits count. Fixed release parity in both seats before games. Report paired 95% score interval, both colors and activation. A lower bound above .5 with zero forfeits supports a head-to-head advantage. Independent opponents needed for transfer.")
    out=HERE/"match-200-protocol.json"
    if out.exists():assert json.loads(out.read_bytes())==p
    else:out.write_text(json.dumps(p,indent=2)+"\n")


if __name__=="__main__":
    register()
