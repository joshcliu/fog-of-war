"""Count normal-search roots that can be ruled out because the arena supplied another turn."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,fow_moves,observation,outcome,position_key

ID="local-live-observation-2026-11-15-v1"
PLAN=ROOT/"benchmarks/plans"/(ID+".json")
PANELS=("sketch5-submission-composition-2026-11-13-v1","sketch5-public-shortlist-origins-2026-11-14-v1")


def rank(*args):
    return sha256(json.dumps(["live-observation:v1",*args]).encode()).hexdigest()


def register():
    from datetime import datetime,timezone
    pins={};games=[];histories=set()
    for panel in PANELS:
        seen=set()
        for folder in sorted((ROOT/"results"/panel).glob("population-*/game"),key=lambda f:rank(f.parent.name)):
            seed=int(folder.parent.name.split("-")[-2])
            if seed in seen:continue
            archive=read(folder/"replay.json")
            signature=rank([f["move"] for f in archive["frames"][1:]])
            if signature in histories:continue
            assert read(folder/"audit.json")["passed"]
            rows=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
            choices=[r["ply"] for r in rows if 14<=r["ply"]<len(archive["frames"])-3
                     and r["source"]=="search" and len(r["roots"])>=2]
            if not choices:continue
            seen.add(seed);histories.add(signature)
            games.append(dict(panel=panel,folder=str(folder.relative_to(ROOT)),seed=seed,
                              plies=sorted(sorted(choices,key=lambda ply:rank(folder.parent.name,ply))[:3])))
            for f in ("replay.json","candidate.jsonl","audit.json","commands.json"):
                pins[str((folder/f).relative_to(ROOT))]=sha(folder/f)
    for f in ("vendor/mit-starter/referee.py","benchmarks/emergency_portfolio/survival_filter.py"):
        pins[f]=sha(ROOT/f)
    save(PLAN,dict(id=ID,output="results/"+ID,registeredAt=datetime.now(timezone.utc).isoformat(),games=games,pins=pins,
         method="One seed per panel, shared trajectories deduplicated across panels. Up to three hash-chosen ordinary midgame turns per seed with >=2 sampled roots and another genuine own decision ahead. Apply recorded own move on every unique private root. Among post-move vision-compatible branches, distinguish immediate official king-capturable endings. Enumerate possible enemy replies where an impossible branch might leak through; compare the next private view, require live children, deduplicate by placement, turn and FoW castling/EP rights. This excludes move counters and unknown repetitions from the reachability claim. Check actual prefixes as negative controls. Report branches and endpoints produced only from impossible parents inside the frozen sample. Advance a native prototype if >=2 independent games in each panel have such an endpoint and the real prefix survives all checks. Audit of search-root samples, not a census of retained belief."))


def lost(board):
    return board.is_attacked_by(board.turn,board.king(not board.turn))


def identity(board):
    return " ".join(board.fen(en_passant="xfen").split()[:4])


def check(roots, move, side, views):
    layers=defaultdict(list)
    for fen in sorted(set(roots)):
        b=FowBoard(fen)
        assert b.turn==side and observation(b,side)==views[0]
        assert move in {m.uci() for m in fow_moves(b)}
        b.push_uci(move)
        if observation(b,side)==views[1]:
            layers[lost(b)].append((fen,b))
    groups={False:set(),True:set()}
    example=None
    if layers[True]:
        for dead,parents in layers.items():
            for fen,b in parents:
                for reply in fow_moves(b):
                    b.push(reply)
                    if observation(b,side)==views[2] and outcome(b,Counter()) is None:
                        groups[dead].add(identity(b))
                        if dead and example is None:example=dict(root=fen,move=move,hypotheticalReply=reply.uci(),descendant=identity(b))
                    b.pop()
    return dict(roots=len(set(roots)),matched=len(layers[False])+len(layers[True]),impossible=len(layers[True]),
                leaked=len(groups[True]),exclusive=len(groups[True]-groups[False]),example=example)


def run():
    p=read(PLAN);out=ROOT/p["output"]
    for k,v in p["pins"].items():assert sha(ROOT/k)==v,k
    records=[]
    for g in p["games"]:
        folder=ROOT/g["folder"]
        frames=read(folder/"replay.json")["frames"]
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        board=FowBoard();reps=Counter({position_key(board):1})
        # Before consulting root choices, verify the actual ongoing prefix was always live.
        for j in range(max(g["plies"])+3):
            assert outcome(board,reps) is None
            assert all(observation(board,s)==frames[j][key] for s,key in ((True,"white"),(False,"black")))
            if j in g["plies"]:
                r=rows[j];side=board.turn;k="white" if side else "black"
                assert r["move"]==frames[j+1]["move"]
                views=[frames[i][k] for i in (j,j+1,j+2)]
                row=check(r["roots"],r["move"],side,views)
                records.append(dict(panel=g["panel"],game=folder.parent.name,ply=j,**row))
            board.push_uci(frames[j+1]["move"]);reps[position_key(board)]+=1
    panels={}
    for panel in PANELS:
        rows=[r for r in records if r["panel"]==panel]
        panels[panel]=dict(games=len({r["game"] for r in rows}),turns=len(rows),
                           **{k:sum(r[k] for r in rows) for k in ("roots","matched","impossible","leaked","exclusive")},
                           affectedTurns=sum(r["impossible"]>0 for r in rows),
                           exclusiveGames=len({r["game"] for r in rows if r["exclusive"]>0}))
    save(out/"protocol.json",p);save(out/"rows.json",records)
    save(out/"audit.json",dict(panels=panels,gate=all(v["exclusiveGames"]>=2 for v in panels.values())))
    print(panels)


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--register",action="store_true");a=ap.parse_args()
    with compute_slot(ID):
        if a.register:register()
        else:run()
