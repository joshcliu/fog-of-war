"""Compare early opposing replies across all search roots, then resolve private continuations."""
from collections import Counter, defaultdict
from ctypes import POINTER, Structure, byref, c_char, c_char_p, c_double, c_int, create_string_buffer
from dataclasses import dataclass, field
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from benchmarks.strategic_options.history_plans import root_weights,tracker
from benchmarks.strategic_options.policy import Options, safe_menu, strings
from benchmarks.strategic_options.survey import model_paths
from research.joint_history_player import PrivateHistory
from research.search_apprentice import Apprentice


class Edge(Structure):
    _fields_=[("move",c_char*6),("view",c_char*65),("fen",c_char*256),("prior",c_double),("value",c_double),("terminal",c_int)]


@dataclass
class Group:
    paths: Counter=field(default_factory=Counter)
    mass: float=0.
    shallow: float=0.
    priority: float=0.


@dataclass
class World:
    value: float
    # Each nomination contains the following observation, its value, and its reply mass.
    nominations: tuple=()


class FirstReply:
    def __init__(self,library,weights):
        self.engine=Options(library,*model_paths())
        self.lib=self.engine.lib
        self.lib.fr_edges.argtypes=[c_char_p,c_char_p,c_char_p,POINTER(c_double),POINTER(c_double),
            POINTER(c_char),POINTER(c_char),POINTER(c_char),POINTER(c_double),POINTER(Edge),c_int]
        self.lib.fr_deepen.argtypes=[POINTER(c_char_p),POINTER(c_double),c_int,c_char_p,POINTER(c_double),
            POINTER(c_double),c_double,POINTER(c_double),POINTER(c_int)]
        self.net=Apprentice()
        self.net.load_state_dict(torch.load(weights,map_location="cpu",weights_only=True))
        self.net.eval()

    def expand(self,fen,view,act):
        first,before,after=[create_string_buffer(65) for _ in range(3)]
        terminal=c_double()
        rows=(Edge*256)()
        n=self.lib.fr_edges(fen.encode(),view.encode(),act.encode(),self.engine.odds,self.engine.head,
                            first,before,after,byref(terminal),rows,len(rows))
        if n == -1: raise ValueError("Invalid action, root, or private view")
        if n == -2:return None
        if n == 0:return terminal.value
        return first.value,(before.value,after.value),rows[:n]

    @torch.inference_mode()
    def response(self,white,views,rows,cache):
        ordered=sorted(range(len(rows)),key=lambda i:rows[i].move)
        menu=tuple(rows[i].move.decode() for i in ordered)
        key=(white,views,menu)
        if key not in cache:
            history=PrivateHistory(white)
            for v in views:history.observe(v.decode())
            encoded=history.encode([chess.Move.from_uci(m) for m in menu])
            logits,risk,_=self.net(*(torch.from_numpy(x)[None] for x in encoded))
            p=self.net.played(logits,risk,torch.ones_like(risk,dtype=torch.bool))[0].softmax(0).tolist()
            cache[key]=dict(zip(menu,p,strict=True))
        prob=cache[key]
        q=np.array([prob[r.move.decode()] if r.prior>0 else 0. for r in rows])
        assert np.isfinite(q).all() and q.sum()>0
        return q/q.sum()

    def deepen(self,group,view,deadline):
        fens=list(group.paths)
        masses=(c_double*len(fens))(*(group.paths[f] for f in fens))
        value,move=c_double(),c_int()
        status=self.lib.fr_deepen(strings(fens),masses,len(fens),view,self.engine.odds,self.engine.head,
                                  deadline-monotonic(),byref(value),byref(move))
        if status==0:raise TimeoutError
        if status!=1:raise ValueError("Private continuation had no common legal action")
        return value.value

    def board_value(self,data,weight,groups,white,cache,forecast):
        if isinstance(data,float):
            forecast["terminal"]+=weight
            return World(data)
        first,views,rows=data
        p=np.array([r.prior for r in rows])
        assert abs(p.sum()-1)<1e-8
        q=self.response(white,views,rows,cache)
        blend=(p+q)*.5
        ordinary=min(np.flatnonzero(p>0),key=lambda i:(-p[i],rows[i].move))
        other=[i for i in np.flatnonzero(p>0) if i!=ordinary]
        nominations={ordinary}
        if other:nominations.add(min(other,key=lambda i:(-q[i],rows[i].move)))
        checks=[]
        for i,(r,prob) in enumerate(zip(rows,blend,strict=True)):
            if not prob:continue
            w=weight*prob
            forecast["behavior",r.move.decode()]+=weight*p[i]
            forecast["mixture",r.move.decode()]+=w
            if r.terminal:continue
            key=(first,r.view)
            g=groups[key]
            g.mass+=w
            g.shallow+=w*r.value
            g.paths[r.fen.decode()]+=w
            if i in nominations:checks.append((key,r.value,w))
        return World(float(sum(w*r.value for w,r in zip(blend,rows,strict=True))),tuple(checks))

    def decide(self,row,views,actions,deadline,compare=False):
        start=monotonic()
        default=dict(choice=0,reason="ineligible",changed=False)
        if actions[0]!=row["move"] or len(set(actions))!=2 or actions[1] not in safe_menu(row):
            return default
        if not row["roots"]:return default
        hero=row["ply"]%2==0
        instrument=tracker(hero)
        for frame in views:instrument.observe(frame)
        roots=row["roots"]
        weights=root_weights(instrument,roots)
        paths=[]
        try:
            for fen,w in zip(roots,weights,strict=True):
                if monotonic()>=deadline: raise TimeoutError
                a,b=[self.expand(fen,views[-1],m) for m in actions]
                if a is None or b is None:
                    assert a is None and b is None
                    continue
                paths.append((a,b,w))
            if not paths:return default
            norm=sum(w for _,_,w in paths)
            groups=[defaultdict(Group),defaultdict(Group)]
            forecasts=[Counter(),Counter()]
            base=[0.,0.]
            cache={}
            reversing=0
            for a,b,w in paths:
                if monotonic()>=deadline:raise TimeoutError
                worlds=[self.board_value(arm,w/norm,groups[k],not hero,cache,forecasts[k])
                        for k,arm in enumerate((a,b))]
                gap=worlds[1].value-worlds[0].value
                seen=False
                for k,world in enumerate(worlds):
                    base[k]+=w/norm*world.value
                    for key,value,mass in world.nominations:
                        perturbed=gap+(1 if k else -1)*(value-world.value)
                        if (perturbed>=.03)!=(gap>=.03):
                            groups[k][key].priority+=mass*abs(perturbed-gap)
                            seen=True
                reversing+=seen
            if monotonic()>=deadline:raise TimeoutError
            vals={s:base.copy() for s in (("target","mass","oracle") if compare else ("target",))}
            counts=[]
            massCovered=[]
            for k,tab in enumerate(groups):
                priority=sorted((g for g in tab if tab[g].priority>0),key=lambda g:(-tab[g].priority,g))[:6]
                sets={"target":priority}
                counts.append(len(priority))
                massCovered.append(sum(tab[g].mass for g in priority))
                if compare:
                    sets["mass"]=sorted(tab,key=lambda g:(-tab[g].mass,g))[:len(priority)]
                    sets["oracle"]=list(tab)
                saved={}
                for arm,keys in sets.items():
                    for key in keys:
                        if key not in saved:
                            saved[key]=self.deepen(tab[key],key[1],deadline)-tab[key].shallow
                        vals[arm][k]+=saved[key]
            if monotonic()>=deadline:raise TimeoutError
            indices={s:int((s=="oracle" or any(counts)) and v[1]-v[0]>=.03) for s,v in vals.items()}
            time_elapsed=monotonic()-start
            distributions=[]
            for forecast in forecasts:
                models={}
                for kind in ("behavior","mixture"):
                    moves={key[1]:v for key,v in forecast.items() if isinstance(key,tuple) and key[0]==kind}
                    models[kind]=dict(moves,terminal=forecast["terminal"])
                distributions.append(models)
            for d in distributions:
                assert all(abs(sum(x.values())-1)<1e-8 for x in d.values())
            return dict(choice=indices["target"],changed=bool(indices["target"]),reason="complete",
                        choices=indices,values=vals,base=base,deepGroups=counts,groupMass=massCovered,
                        reversingWorlds=reversing,worlds=len(paths),uniqueDefenderViews=len(cache),
                        seconds=time_elapsed,forecasts=distributions)
        except TimeoutError:
            return dict(choice=0,changed=False,reason="deadline",seconds=monotonic()-start)
