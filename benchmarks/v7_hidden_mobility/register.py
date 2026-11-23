"""Freeze the candidate, representative opening blocks and comparison before outcomes."""
from hashlib import sha256
import json
from pathlib import Path
import random
from zipfile import ZipFile
import chess

ROOT=Path(__file__).resolve().parents[2]
STUDY="sketch5-v7-hidden-mobility-2026-11-22-v2"
MODULE=Path(__file__).parent
def digest(p):return sha256(p.read_bytes()).hexdigest()
def register():
    parent=json.loads((ROOT/"benchmarks/plans/sketch5-v7-compiled-view-field-2026-11-22-v2.json").read_text())
    plan={k:parent[k] for k in ("release","frozenExperiment","modelPython","reserveBrain","stockfish","mistyArchive")}
    upload={k:v for k,v in parent["hashes"].items() if not k.startswith("results/")}
    frozen={k:v for k,v in parent["remoteHashes"].items() if k.startswith(plan["frozenExperiment"]+"/") or
            k in (plan["reserveBrain"],plan["stockfish"],plan["mistyArchive"]) or k.startswith(("benchmarks/","vendor/","scripts/"))}
    archive=ROOT/"dist/fogitos-v7-tactical32.zip"
    assert digest(archive)==plan["release"]
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/"):
                assert sha256(z.read(name)).hexdigest()==frozen[plan["frozenExperiment"]+"/sources/"+Path(name).name]
        assert sha256(z.read("bin/brain")).hexdigest()==frozen[plan["frozenExperiment"]+"/brain"]
        for embedded,local in (("player.py","benchmarks/v5_deadline_reserve/player.py"),("bin/stockfish14",plan["stockfish"])):
            assert sha256(z.read(embedded)).hexdigest()==(frozen[local] if local in frozen else digest(ROOT/local))
    for p in [*(MODULE/n for n in ("arena.py","build.py","field.py","register.py")),MODULE/"mobility.inc",ROOT/"vendor/mit-starter/baseline.py",
              ROOT/"benchmarks/v7_compiled_view/field.py",ROOT/"benchmarks/v7_opening_clocks/bank_playing.py"]:
        upload[str(p.relative_to(ROOT))]=digest(p)
    rng=random.Random(319801073)
    lines=[]
    while len(lines)<13:
        b=chess.Board()
        moves=[]
        for i in range(4):
            choices=sorted(m.uci() for m in b.legal_moves if not b.is_capture(m) and not b.gives_check(m)
                           and b.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                           and (b.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            m=rng.choice(choices)
            moves.append(m)
            b.push_uci(m)
        if moves not in lines:lines.append(moves)
    plan.update(id=STUDY,output="results/"+STUDY,hashes=upload,remoteHashes=frozen,arms=["ordinary","challenger"],
        opponents=["v7","v6","misty","greedy"],clock=[180,2],safetyClock=[180,2],
        firstSeed=3198010001,safetySeed=3198000001,probeSeed=3198001234,bootstrapSeed=3198010143,
        openings=lines[1:],safetyOpenings=lines[:1],
        resources=dict(maximumWorkers=48,placementSampleSeconds=1,reserveGiB=48,rssGateGiB=12),
        question="Can hiding quiet moves and acquiring private observations steer search-based opponents into costly ambiguity without losing points to other families?",
        candidate="One frozen variant. On the completed v7 root, compare quiet nonterminal alternatives within .04 native utility. No increase in sampled one-reply king exposure. Require one bit net improvement in opponent indistinguishable sibling actions plus entropy of our own next sighting. Price one bit at .02 native utility. All realized current root mass. Keep incumbent on timeout at 8ms. Retain v7 reserve recovery.",
        evaluation="No selection by safety scores. Safety requires completed audited games, zero forfeits and a changed move. Fresh frozen field uses four-ply openings drawn without replacement before games. Same board prefix, bot seeds and initial clock for both arms in each seat. Prefix work is charged. Post-opening field is free play. Matched interval uses whole openings with all opponents/colors shared. Forfeits count. Never reroll. Engines see only their own observations and prescribed own opening actions.",
        selection=">=60% head to head vs v7 and positive matched gain there; equal-field paired gain >=5pp with lower 95% bootstrap above zero, no negative rival delta and zero forfeits. Replicate independently before recommending a new incumbent.")
    dest=ROOT/"benchmarks/plans"/(STUDY+".json")
    if dest.exists(): assert json.loads(dest.read_text())==plan
    else: dest.write_text(json.dumps(plan,indent=2,sort_keys=True)+"\n")
    print(dest.name)
if __name__=="__main__":register()
