"""Read only the mover's private history and RC13's root values and risks."""
import copy
import json
import math
from pathlib import Path

DATA=json.loads(Path(__file__).with_name('model.json').read_text())


def predict(features):
    transform=DATA['standardization']
    x=[1.]+[(float(v)-m)/s for v,m,s in zip(features,transform['mean'],transform['sd'])]
    beta=DATA['coefficients']['action']
    if len(beta)!=len(x):raise ValueError('Model dimension mismatch')
    z=[sum(a*b[j] for a,b in zip(x,beta)) for j in (0,1)]+[0.]
    e=[math.exp(v-max(z)) for v in z]
    p=[v/sum(e) for v in e]
    return p[0],p[0]+.5*p[1]


def alternatives(history, view, actual, row):
    next_turn=history.turn+1
    menu=row.get('outcomeOptions','')
    if next_turn<20 or next_turn%5 or not menu or row.get('kingOverride') or row.get('decisionSource')!='search':
        return None
    options={}
    for item in menu.split():
        action,value,risk=item.split(',')
        if action in options:raise ValueError('Duplicate legal root action')
        options[action]=float(value),float(risk)
    if actual!=row['outcomeOriginal'] or actual not in options:raise ValueError('Worker and supervisor choice disagree')
    original_value,original_risk=options[actual]
    scores={}
    for action,(value,risk) in options.items():
        if value<original_value-.04 or risk>original_risk+.01:continue
        temp=copy.copy(history)
        temp.history=history.history.copy()
        scores[action]=predict(temp.decision(view,action))
    w,p=scores[actual]
    candidates=[a for a,(pw,pp) in scores.items() if a!=actual and pw>=w+.03 and pp>=p+.01]
    if not candidates:return None
    picked=min(candidates,key=lambda a:(-scores[a][0],a))
    return dict(ordinary=actual,alternative=picked,ordinaryWP=[w,p],alternativeWP=scores[picked],
                ordinaryNative=[original_value,original_risk],alternativeNative=options[picked],
                scored=len(scores),rootActions=len(options))
