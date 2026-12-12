"""Fit counterfactual move differences from the search evidence available on our turn."""
from collections import Counter
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import ctypes as C
import numpy as np

from benchmarks.contextual_search.reply_views import kernel
from benchmarks.contextual_search.return_policy import empirical

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"results/local-private-followup-advantage-2026-11-16-v1"
FEATURES=("native","nativeValue","kingExposure","winMass","oracle","sharedMinusOracle","viewSD")
ARMS={"solver":2,"clairvoyant":5,"shared":7}


@lru_cache(maxsize=1)
def evaluator():
    model=kernel()[0]
    fn=C.CDLL(str(OUT/"followup.so")).shared_followup
    double_ptr=C.POINTER(C.c_double)
    fn.argtypes=[C.POINTER(C.c_char_p),double_ptr,C.c_int,C.c_char_p,C.c_int,C.c_char_p,
                 double_ptr,double_ptr,double_ptr]
    fn.restype=C.c_int
    return model,fn


def forecast(worlds,view,white,move):
    model,fn=evaluator()
    count=len(worlds)
    fens=(C.c_char_p*count)(*[f.encode() for f in worlds])
    weights=(C.c_double*count)(*worlds.values())
    result=(C.c_double*8)()
    rc=fn(fens,weights,count,view.encode(),white,move.encode(),model.logits,model.weights,result)
    if rc<0:
        raise ValueError(f"private follow-up kernel rejected {move} with {rc}")
    return list(result) if rc else None


def search_values(record):
    guard=record.get("kingGuard") or {}
    values=guard.get("values") or record.get("values") or {}
    return {m:float(v) for m,v in values.items() if isinstance(v,(int,float)) and np.isfinite(v)}


def private_options(record,legal):
    """The deployment menu is generated independently in each information set."""
    values=search_values(record)
    native=record["move"]
    alternatives=sorted((m for m in legal if m!=native and m in values),key=lambda m:(-values[m],m))
    return [native,*alternatives[:2]]


def evidence(record,view,white,actions):
    roots=empirical(record.get("roots") or [])
    values=search_values(record)
    features,raw={},{}
    for move in sorted(set(actions)&set(values)) if roots else []:
        x=forecast(roots,view,white,move)
        if x is None:
            continue
        accepted,exposure,win_mass,oracle,shared,view_sd,_,_=x
        if not 0<accepted<=1+1e-8 or not 0<=shared<=oracle+1e-10:
            raise ValueError("invalid normalized forecast")
        features[move]=[float(move==record["move"]),values[move],exposure,win_mass,
                        oracle,shared-oracle,view_sd]
        raw[move]=x
    return features,raw


def fit(rows,dimension):
    by_group=Counter(r["group"] for r in rows)
    design,targets,weights=[],[],[]
    for r in rows:
        pairs=list(combinations(sorted(r["features"]),2))
        for a,b in pairs:
            design.append(np.subtract(r["features"][a][:dimension],r["features"][b][:dimension]))
            targets.append(r["points"][a]-r["points"][b])
            weights.append(1/(len(by_group)*by_group[r["group"]]*len(pairs)))
    X=np.asarray(design)
    y=np.asarray(targets)
    w=np.asarray(weights)
    assert abs(w.sum()-1)<1e-8
    scales=np.maximum(np.sqrt(w@(X**2)),.05)
    Z=X/scales
    beta=np.linalg.solve(Z.T@(w[:,None]*Z)+.10*np.eye(dimension),Z.T@(w*y))
    return dict(features=list(FEATURES[:dimension]),coefficients=(beta/scales).tolist())


def choose(weights,features,options,native):
    if native not in features:
        return native
    coef=weights["coefficients"]
    candidates=set(features).intersection(options)
    return min(candidates,key=lambda a:(-np.dot(features[a][:len(coef)],coef),a!=native,a))
