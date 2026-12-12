"""Check four-ply certificates and sealed private policies using the course referee."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.paper_clock.study import save,sha
from benchmarks.rc1_defense_hazard.study import read_game
from benchmarks.rc1_material_defense.review import material
from benchmarks.rc1_quiet_tactics.study import read,stable

@contextmanager
def played(b,visits,move):
    b.push(move)
    key=referee.position_key(b)
    visits[key]+=1
    try:yield
    finally:
        visits[key]-=1
        b.pop()

def actor_won(end,actor):
    return end[0]==("1-0" if actor else "0-1")

def secured(b,visits,move,actor,start):
    with played(b,visits,move):
        outcome=referee.outcome(b,visits)
        if outcome:return actor_won(outcome,actor)
        for reply in referee.fow_moves(b):
            with played(b,visits,reply):
                final=referee.outcome(b,visits)
                ok=actor_won(final,actor) if final else material(b,actor)>=start+3
            if not ok:return False
        return True

def certify(b,visits,action,policy=None):
    actor=b.turn;start=material(b,actor)
    if b.is_capture(action) or action.promotion:return False,[]
    examples=[]
    with played(b,visits,action):
        if referee.outcome(b,visits):return False,[]
        first=referee.observation(b,actor)
        for defense in referee.fow_moves(b):
            with played(b,visits,defense):
                out=referee.outcome(b,visits)
                if out:
                    if not actor_won(out,actor):return False,[]
                    examples.append((defense.uci(),"terminal"))
                    continue
                obs=first+referee.observation(b,actor)
                found=None
                for take in referee.fow_moves(b):
                    if not (b.is_capture(take) or take.promotion):continue
                    if policy is not None and take.uci()!=policy.get(obs):continue
                    if secured(b,visits,take,actor,start):
                        found=take.uci();break
                if found is None:return False,[]
                examples.append((defense.uci(),found))
    return True,examples

def replay(g,ply):
    b=referee.FowBoard();visits=Counter({referee.position_key(b):1});frames=g["frames"]
    for f in frames[1:ply+1]:
        b.push_uci(f["move"]);visits[referee.position_key(b)]+=1
    assert b.halfmove_clock<=5 and referee.outcome(b,visits) is None
    return b,visits

def main(out):
    sealed=read(out/"sealed-manifest.json");rows=read(out/"census.json");cases=read(out/"private-selection.json")
    by_id={r["id"]:r for r in rows}
    assert len(by_id)==len(rows) and len({r["seed"] for r in cases})==len(cases)
    scores=defaultdict(Counter);examples=[];public_teams=defaultdict(Counter)
    strata=defaultdict(list);panels=defaultdict(Counter)
    for r in rows:
        assert sha(ROOT/r["path"])==r["sha"]
        panel=panels[r["panel"]];panel["games"]+=1;panel["turns"]+=len(r["turns"])
        for e in r["turns"]:
            won=e["played"] in e["moves"]
            panel["immediate"]+=e["immediate"];panel["setup"]+=bool(e["moves"]);panel["converted"]+=won
            if e["moves"]:public_teams[r["team"]].update(dict(opportunities=1,selected=int(won)))
            tag="selected" if won else "miss" if e["moves"] else "immediate" if e["immediate"] else "none"
            strata[r["panel"],tag].append((r,e))
    assert panels==sealed["panels"]
    tested=[]
    for (panel,tag),pairs in strata.items():
        for r,e in sorted(pairs,key=lambda a:stable("quiet-independent",a[0]["id"],a[1]["ply"]))[:2]:
            g=read_game(ROOT/r["path"]);b,visits=replay(g,e["ply"]);actor=b.turn;start=material(b,actor)
            root_menu=referee.fow_moves(b)
            def immediate(move):
                if b.is_capture(move) or move.promotion:return secured(b,visits,move,actor,start)
                with played(b,visits,move):
                    terminal=referee.outcome(b,visits)
                    return bool(terminal and actor_won(terminal,actor))
            direct=any(immediate(m) for m in root_menu)
            assert direct==e["immediate"]
            moves=sorted(m.uci() for m in root_menu if not direct and certify(b,visits,m)[0])
            assert moves==e["moves"],(r["id"],e["ply"],moves,e["moves"])
            tested.append([r["id"],e["ply"],len(root_menu),tag])
    for c,receipt in zip(cases,sealed["sealed"],strict=True):
        folder=out/receipt["path"];s=read(folder/"sealed.json");assert sha(folder/"sealed.json")==receipt["digest"]
        r=by_id[c["id"]];e=next(e for e in r["turns"] if e["ply"]==c["ply"]);g=read_game(ROOT/r["path"])
        b,visits=replay(g,c["ply"]);side=c["side"]
        stream=[]
        for i,frame in enumerate(g["frames"][:c["ply"]+1]):
            stream.append("view "+frame[side])
            if i%2==int(side=="black") and i<c["ply"]:stream.append("move "+g["frames"][i+1]["move"])
        assert (folder/"input.txt").read_text()=="\n".join(stream)+"\n" and sha(folder/"input.txt")==s["inputHash"]
        group=scores[c["tag"]];group["selected"]+=1
        row=dict(game=c["id"],ply=c["ply"],side=side,played=e["played"],trueSetups=e["moves"],tag=c["tag"])
        if "censored" in s:
            group["censored"]+=1;row["censored"]=s["censored"]
        else:
            group["reconstructed"]+=1;chosen=s["choice"]
            assert (chosen!="-")==(s["covered"]*2>=s["draw"] and s["immediate"]*2<s["draw"])
            committed=chosen!="-"
            group["proposed"]+=committed
            valid,follow=certify(b,visits,b.parse_uci(chosen),s["policy"]) if committed else (False,[])
            assert not valid or chosen in e["moves"]
            group["certifiedOnPhysicalBoard"]+=valid
            row.update(choice=chosen,covered=s["covered"],sample=s["draw"],positions=s["positions"],valid=valid,follow=follow)
        examples.append(row)
    gate=(scores["miss"]["reconstructed"]>=8 and scores["control"]["reconstructed"]>=8 and scores["miss"]["certifiedOnPhysicalBoard"]>=4 and scores["control"]["proposed"]<=1 and all(c["setup"]>c["converted"] for k,c in panels.items() if k!="public"))
    report=dict(gate=gate,counts=panels,teamCounts=public_teams,privateCounts=scores,examples=examples,checkedMenus=tested,
                verifier=sha(Path(__file__)),sealed=sha(out/"sealed-manifest.json"))
    save(out/"audit.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("checkedMenus","examples")}),flush=True)

if __name__=="__main__":main(Path(sys.argv[1]))
