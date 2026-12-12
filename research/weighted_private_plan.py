"""Fit a contingent move plan from a weighted sample of complete hidden worlds."""
import math

from research.observation_planner import best


def fit_weighted(samples, weights):
    if len(samples)!=len(weights) or not samples or any(w<0 or not math.isfinite(w) for w in weights):
        raise ValueError("Invalid model weights")
    if not math.isclose(math.fsum(weights),1.,abs_tol=1e-8):
        raise ValueError("World masses must sum to one")
    menu=set(samples[0])
    if not menu or any(set(row)!=menu for row in samples):
        raise ValueError("Root private actions disagree")
    all_choices,values={},{}
    for first in sorted(menu):
        aggregated={}
        score=0.
        for row,mass in zip(samples,weights,strict=True):
            if mass==0.:continue
            reply=row[first]
            if reply.terminal is not None:
                score+=mass*reply.terminal
                continue
            if reply.observations not in aggregated:
                aggregated[reply.observations]=dict.fromkeys(reply.values,0.)
            amounts=aggregated[reply.observations]
            if amounts.keys()!=reply.values.keys():
                raise ValueError("Indistinguishable private histories disagree on available actions")
            for action,val in reply.values.items():
                amounts[action]+=mass*val
        choices={}
        for view,amounts in aggregated.items():
            choices[view]=best(amounts)
            score+=amounts[choices[view]]
        values[first]=score;all_choices[first]=choices
    return best(values),all_choices,values
