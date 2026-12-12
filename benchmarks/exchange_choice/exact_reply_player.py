"""Compare two legal moves under a hidden-world mixture of full private reply menus."""
from collections import Counter
from pathlib import Path
import time
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, observation
from benchmarks.exchange_choice import followup_rollout as rollout, tactical_menus as tactics
from benchmarks.exchange_choice.terminal_rules_audit import referee_points
from research.full_menu_player import private_view


def challenger(row):
    guard=row.get("kingGuard") or {}
    if (not guard.get("completed") or guard.get("output")!=row["move"] or
        (guard.get("digest"),guard.get("endpoint"))!=(row["digest"],row["endpoint"])):
        return None
    native=row["move"];values=guard["values"];counts=guard["counts"];n=guard["worlds"]
    if not n or native not in values or counts[native][0]!=n:
        return None
    high=max(values.values())
    return next((m for m in sorted(values,key=lambda m:(-values[m],m))
                 if m!=native and np.isfinite(values[m]) and high-values[m]<=.2 and
                 counts[m][0]==n and counts[m][1]<=counts[native][1]),None)


def action_score(root, move, model, coef, ply, cache, deadline):
    if time.monotonic()>=deadline:return None
    if root.points is not None:return root.points
    node=root.after(move)
    if node.points is not None:return node.points
    focal=root.focal;side=not focal
    menu,base,_=node.distribution(model,ply+1,cache["menus"])
    key=(node.before,node.view(side),tuple(menu))
    if coef is None:
        probs=base
    else:
        if key not in cache["prob"]:
            features=tactics.action_features(key[1],key[0],side,menu)
            logits=features@coef+np.log(base)
            w=np.exp(logits-logits.max())
            cache["prob"][key]=.5*(base+w/w.sum())
        probs=cache["prob"][key]
    total=0.
    pending=Counter()
    for m,p in zip(menu,probs,strict=True):
        if time.monotonic()>=deadline:return None
        b=node.board
        b.push(m)
        try:
            value=referee_points(b,focal)
            if value is None:
                views=observation(b,focal),observation(b,side)
                if views not in cache["value"]:
                    pending[views]+=float(p)
                    continue
                value=cache["value"][views]
            total+=p*value
        finally:
            b.pop()
    if pending:
        keys=list(pending)
        views=np.stack([private_view(v,s) for k in keys for v,s in zip(k,(focal,side),strict=True)])
        turn=np.tile([True,False],len(keys))
        states=model.states(views,np.zeros_like(views),turn,ply+2)
        vals=model.values(states).reshape(-1,2)
        for k,(own,opp) in zip(keys,vals,strict=True):
            value=(2.+float(own)-float(opp))/4
            cache["value"][k]=value
            total+=pending[k]*value
    return float(total)


def choose(roots, actions, ply, model, coef, seconds=.4, margin=.03):
    start=time.monotonic()
    deadline=start+max(0.,seconds-.005)
    cache={"menus":{},"prob":{},"value":{}}
    moves=[chess.Move.from_uci(a) for a in actions]
    total=np.zeros(len(moves))
    done=0
    partial_seconds=None
    readout=0
    counts=Counter(roots)
    # Retain draws in supplied random order. Per-world memoization speeds exact
    # duplicates without bringing a later occurrence's mass into an early prefix.
    world_scores={}
    for fen in roots:
        if time.monotonic()>=deadline:break
        if fen not in world_scores:
            root=rollout.Position(FowBoard(fen),ply%2==0)
            if root.board.turn!=root.focal:raise ValueError("private root has the wrong acting seat")
            scores=[]
            for m in moves:
                value=action_score(root,m,model,coef,ply,cache,deadline)
                if value is None:break
                scores.append(value)
            if len(scores)!=len(moves):break
            world_scores[fen]=scores
        if time.monotonic()>=deadline:break
        done+=1
        total+=world_scores[fen]
        if done>=min(8,len(roots)):
            if partial_seconds is None:partial_seconds=time.monotonic()-start
            readout=int(total[1]-total[0]>done*margin)
    return dict(selected=readout,done=done,roots=len(roots),distinct=len(counts),firstPublished=partial_seconds,
                values=(total/done).tolist() if done else [],seconds=time.monotonic()-start)
