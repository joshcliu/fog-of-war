"""Reconstruct the losing player's exact private histories through an early opening loss."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_counteropening.grade_routes import load_roster, digest
from benchmarks.v6_counteropening.learn import event
from benchmarks.v6_belief_parallel.playing import audit_replay

def fit_replies(games):
    counts = defaultdict(Counter)
    for g in games:
        color = g.defender
        key = color[0]
        for i,(f,nxt) in enumerate(zip(g.frames,g.frames[1:])):
            key = event(key,"o",f[color])
            if i%2 == int(color=="black"):
                action = nxt["move"]
                counts[key][action] += 1
                key = event(key,"a",action)
    return counts

def rebuild(side, views, own, model):
    defender = not side
    initial = referee.FowBoard()
    assert referee.observation(initial,side) == views[0]
    firstkey = event("w" if defender else "b","o",referee.observation(initial,defender))
    paths = [(initial,firstkey,1.)]
    for i,view in enumerate(views[1:]):
        next_paths = []
        for b,hist,prior in paths:
            is_our = b.turn==side
            legal = list(referee.fow_moves(b))
            menu = [chess.Move.from_uci(own[i])] if is_our else legal
            frequencies = model.get(hist,{})
            if not is_our:
                assert set(frequencies).issubset({a.uci() for a in legal})
            for m in menu:
                assert m in legal
                candidate=b.copy(stack=False)
                candidate.push(m)
                if referee.observation(candidate,side)!=view:continue
                if candidate.is_attacked_by(candidate.turn,candidate.king(not candidate.turn)):continue
                assert candidate.halfmove_clock<100 and i+1<8
                if not referee.fow_moves(candidate):continue
                h=hist
                weight=prior
                if not is_our:
                    uci=m.uci()
                    weight *= (frequencies.get(uci,0)+4./len(legal))/(sum(frequencies.values())+4.)
                    h=event(h,"a",uci)
                h=event(h,"o",referee.observation(candidate,defender))
                next_paths.append((candidate,h,weight))
        paths=next_paths
    states={}
    for b,_,w in paths:
        key=b.fen(en_passant="fen",promoted=True)
        if key not in states:states[key]=[b,0.]
        states[key][1]+=w
    assert states
    return states,len(paths)

def review(folder,row,model):
    d=folder/"first"/row["id"]
    g=json.loads(gzip.decompress((d/"replay.json.gz").read_bytes()))
    audit_replay(g,[180,2])
    color="black" if g["result"]=="1-0" else "white"
    side=color=="white"
    frames=g["frames"][:-1]
    views=[f[color] for f in frames]
    own={i:frames[i+1]["move"] for i in range(len(frames)-1) if i%2==int(not side)}
    states,paths=rebuild(side,views,own,model)
    risks=Counter()
    weighted=Counter()
    mass=sum(w for _,w in states.values())
    first=next(iter(states.values()))[0]
    menu=sorted(m.uci() for m in referee.fow_moves(first))
    for b,w in states.values():
        assert menu==sorted(m.uci() for m in referee.fow_moves(b))
        for uci in menu:
            b.push(chess.Move.from_uci(uci))
            if b.is_attacked_by(b.turn,b.king(side)):
                risks[uci]+=1
                weighted[uci]+=w/mass
            b.pop()
    actual=[f["move"] for f in g["frames"][1:]]
    true_board=referee.FowBoard()
    for uci in actual[:-1]:true_board.push_uci(uci)
    assert true_board.fen(en_passant="fen",promoted=True) in states
    previous=true_board.is_attacked_by(not side,true_board.king(side))
    escapes=[]
    for m in menu:
        true_board.push(chess.Move.from_uci(m))
        if not true_board.is_attacked_by(not side,true_board.king(side)):escapes.append(m)
        true_board.pop()
    true_board.push_uci(actual[-1])
    attackers=[chess.square_name(s) for s in true_board.attackers(not side,true_board.king(side))]
    trace=gzip.decompress((d/(color+".jsonl.gz")).read_bytes()).splitlines()
    terminal=json.loads(trace[-1])
    logged=terminal.get("move")==actual[-1] and terminal.get("decision")==1+(len(actual)-1)//2
    safe=[m for m in menu if not risks[m]]
    return dict(id=row["id"],loser=color,loserIsChallenger=row["color"]==color,moves=actual,previouslyInDanger=previous,
                terminalAttackers=attackers,exactStates=len(states),compatiblePaths=paths,chosenRiskyStates=risks[actual[-1]],
                riskWithLearnedPrior=weighted[actual[-1]],safeOnEveryWorld=safe,actions=len(menu),completeLastTrace=logged,
                hindsightEscapes=escapes,minRiskyStates=min(risks[m] for m in menu),
                fewestRiskyActions=[m for m in menu if risks[m]==min(risks[a] for a in menu)],
                riskByAction={m:[risks[m], weighted[m]] for m in menu},
                native={k:terminal.get(k) for k in ("positions","rootWorlds","carriedWorlds","iterations","bank","strategy","decisionSource")} if logged else None)

def main():
    with compute_slot("Audit exact private tactical exposure on early opening losses"):
        folder=Path(sys.argv[1])
        rows=[json.loads(s) for s in (folder/"closed.jsonl").read_bytes().splitlines()]
        rows=[r for r in rows if r.get("stage")=="first" and r["ok"]]
        cases=sorted((r for r in rows if r["plies"]<=8 and r["reason"]=="King capturable"),key=lambda r:r["id"])
        model=fit_replies(load_roster(False))
        report=dict(closed=len(rows),earlyKingEndings=len(cases),games=[review(folder,r,model) for r in cases])
        out=ROOT/"results/local-v6-opening-rollout-audits-2026-11-21-v1"
        out.mkdir(exist_ok=True)
        version=digest(Path(__file__).read_bytes())[:8]
        name=f"first-{len(rows)}-"+digest(" ".join(sorted(r["id"] for r in rows)).encode())[:8]+"-"+version+".json"
        if (out/name).exists():assert json.loads((out/name).read_bytes())==report
        else:(out/name).write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report))

if __name__=="__main__":main()

