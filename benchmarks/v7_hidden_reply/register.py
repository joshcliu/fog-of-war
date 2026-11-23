"""Freeze the two interventions and their shared out-of-sample field."""
import json
import random
from pathlib import Path
import chess
from benchmarks.v7_hidden_mobility.register import ROOT, digest

HERE=Path(__file__).resolve().parent
STUDY="sketch5-v7-hidden-reply-field-2026-11-23-v1"
PARENT="sketch5-v7-pressure-gate-2026-11-22-v1"
SCORER="results/sketch5-v7-private-reply-expansion-2026-11-22-v1/sources/private_reply.hpp"

def register():
    folder=ROOT/"benchmarks/plans"
    destination=folder/(STUDY+".json")
    p=json.loads((folder/(PARENT+".json")).read_text())
    archived=set()
    for file in folder.glob("*.json"):
        if file==destination:continue
        data=json.loads(file.read_bytes())
        if not isinstance(data,dict):continue
        for key in ("safetyOpenings","openings"):
            for line in data.get(key,[]) or []:
                if isinstance(line,list) and len(line)>=4 and all(isinstance(m,str) for m in line):
                    archived.add(tuple(line[:4]))
    rng=random.Random(3200311027)
    lines=[]
    while len(lines)<13:
        board=chess.Board()
        line=[]
        for _ in range(4):
            choices=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                       and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                       and (board.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            uci=rng.choice(choices)
            line.append(uci)
            board.push_uci(uci)
        if tuple(line) not in archived and line not in lines:lines.append(line)
    base=ROOT/"results"/PARENT
    receipt=json.loads((base/"build.json").read_bytes())
    assert receipt["parent"]==p["release"]==digest(ROOT/"dist/fogitos-v7-tactical32.zip")
    for path,h in [(base/"sources"/k,v) for k,v in receipt["sources"].items()]+[(base/"brain",receipt["brain"])]:
        assert h==digest(path)
        p["remoteHashes"][str(path.relative_to(ROOT))]=h
    p["remoteHashes"][SCORER]=digest(ROOT/SCORER)
    for name in ("register.py","field.py","build.py","contract.inc","reply.hpp","choice.inc"):
        f=HERE/name
        p["hashes"][str(f.relative_to(ROOT))]=digest(f)
    p.update(id=STUDY,output="results/"+STUDY,previousField=PARENT,
        variants=["ordinary","mobility","threat","combined"],
        candidate="Frozen step after native choice, and after targeted mobility if enabled. Beginning on own move five, compare the parent choice and up to five highest native-utility alternatives within 0.10. In each private search world enumerate all legal replies; use the frozen private-view move model on its full menu. Count mass only when the reply exposes the king solely to currently hidden attackers and at least one safe reply exists. No immediate sampled loss increase or win-mass reduction. Minimum gain .04 and .5 times gain must exceed utility cost. Full reach-weight panel in 18ms or abstain. The model never sees referee boards or actual enemy history. Halfmove or repetition decisions follow frozen native terminal handling.",
        question="Do immediate avoidable losses under privately plausible replies buy field points, alone or added to Targeted Hidden Mobility? Are any gains specific to the two Obscuro opponents?",
        evaluation="One safety opening, 32 games; 12 disjoint fresh four-ply match openings, 384 games; 180+2 same prefixes, both seats and seed assignments. First local and remote tactical contract, parity in both seats; safety requires zero forfeits and some changed decision. Count all played games and failures. No strength selection on safety scores. Bootstrap complete opening blocks with all colors, opponents and policies together. Primary comparison combined vs ordinary over the equal-weight field. Also compare combined vs mobility on Obscuro and report other contrasts as exploratory. The greedy baseline is a saturation check. Monitor realized king losses immediately after changed decisions and offer recognition.",
        selection="For independent qualification each candidate needs real threat switches, zero field forfeits, >=60% direct vs frozen v7, positive direct matched gain, at least +5pp equal-field with paired 95% lower bound positive and nonnegative rival deltas. Combined must also outscore mobility on the Obscuro pair. If both pass freeze only the primary combined candidate for independent replication before recommending promotion.",
        firstSeed=3200310001,safetySeed=3200300001,probeSeed=3200304127,bootstrapSeed=3200317123,
        openings=lines[1:],safetyOpenings=lines[:1])
    if destination.exists():
        assert json.loads(destination.read_bytes())==p
    else:
        destination.write_text(json.dumps(p,sort_keys=True,indent=2)+"\n")
    print(destination.relative_to(ROOT))
if __name__=="__main__":register()
