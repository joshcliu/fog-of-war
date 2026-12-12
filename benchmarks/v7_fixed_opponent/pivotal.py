"""Find the next defender information set that can change a root move comparison."""
from collections import defaultdict
from functools import lru_cache
from math import fsum, isclose, isfinite


def reply_difference(game, first, second):
    """Factor second minus first, holding continuations after the rival reply fixed."""
    profile=game.saved_profile()
    first_info=str(game.nodes[game.roots[0]]['info'])
    owner, actions=game.infos[first_info]
    sign=1 if owner else -1
    positions=[actions.index(first),actions.index(second)]
    terms={}
    intercept=0.

    @lru_cache(maxsize=None)
    def value(index):
        node=game.nodes[index]
        if not node['children']:
            return sign*node['whiteValue']
        policy=profile[str(node['info'])]
        return fsum(prob*value(child) for prob,child in zip(policy,node['children'],strict=True))

    for root,weight in zip(game.roots,game.weights,strict=True):
        node=game.nodes[root]
        if str(node['info'])!=first_info:
            raise ValueError('Root moves require one acting information set')
        if weight==0:
            continue
        for polarity,position in zip((-1,1),positions,strict=True):
            reply=game.nodes[node['children'][position]]
            reach=weight*polarity
            if not reply['children']:
                intercept+=reach*sign*reply['whiteValue']
                continue
            if reply['owner']==owner:
                raise ValueError('Expected alternating players')
            info=str(reply['info'])
            coeff=terms.setdefault(info,[0.]*len(reply['children']))
            for j,child in enumerate(reply['children']):
                coeff[j]+=reach*value(child)
    return intercept,terms


def choose(intercept,terms,query,*,budget=None,tolerance=1e-10):
    """Return a sign certificate or an unresolved interval after spending the budget."""
    bounds={i:(min(c),max(c)) for i,c in terms.items()}
    order=sorted(terms,key=lambda i:(bounds[i][0]-bounds[i][1],i))
    # Suffix sums include the remaining worst and best payoff for every history.
    lower=[0.]*(len(order)+1)
    upper=lower.copy()
    for j in reversed(range(len(order))):
        lo,hi=bounds[order[j]]
        lower[j]=lower[j+1]+lo
        upper[j]=upper[j+1]+hi
    known=intercept
    calls=[]
    for j in range(len(order)+1):
        lo,hi=known+lower[j],known+upper[j]
        if lo>tolerance or hi<=tolerance or j==len(order):
            return dict(choice=int(lo>tolerance),interval=[lo,hi],calls=calls)
        info=order[j]
        coeff=terms[info]
        if bounds[info][0]==bounds[info][1]:
            known+=coeff[0]
            continue
        if budget is not None and len(calls)>=budget:
            return dict(choice=None,interval=[lo,hi],calls=calls)
        policy=query(info)
        if (len(policy)!=len(coeff) or any(not isfinite(p) or p<0 for p in policy)
                or not isclose(fsum(policy),1.,rel_tol=0,abs_tol=1e-10)):
            raise ValueError('Invalid defender reply distribution')
        known+=fsum(v*p for v,p in zip(coeff,policy,strict=True))
        calls.append(info)
    raise AssertionError('Unreachable')
