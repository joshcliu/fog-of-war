"""Publish a deep panel, then refine its first-reply estimate on additional compatible worlds."""
from collections import Counter,defaultdict
from time import monotonic

from benchmarks.strategic_options.first_reply import Group
from benchmarks.strategic_options.history_plans import root_weights,tracker
from benchmarks.strategic_options.policy import safe_menu


def decide(model,row,views,actions,ordered,deadline,deep=32,publish=None):
    started=monotonic()
    stages=[]
    def check():
        if monotonic()>=deadline:raise TimeoutError
    def commit(n,base,correction):
        check()
        values=[a+b for a,b in zip(base,correction,strict=True)]
        stage=dict(roots=n,shallow=list(base),values=values,choice=int(values[1]-values[0]>=.03),
                   seconds=monotonic()-started)
        stages.append(stage)
        if publish:publish(stage)
    result=dict(choice=0,stages=stages,reason="ineligible")
    if len(views)==0 or len(actions)!=2 or actions[0]!=row["move"] or actions[1] not in safe_menu(row):return result
    if deep not in (32,128) or len(ordered)!=128 or len(set(ordered))!=128:raise ValueError("Expected 128 distinct search worlds")
    hero=row["ply"]%2==0
    cache={}
    shallow=[];live=[]
    groups=[defaultdict(Group),defaultdict(Group)]
    def mean_live(weights):
        mass=sum(w for w,valid in zip(weights,live,strict=True) if valid)
        return [sum(w*r[k] for w,r in zip(weights,shallow,strict=True))/mass for k in range(2)] if mass else None
    try:
        check()
        inst=tracker(hero)
        for v in views:inst.observe(v)
        raw=[]
        for fen in ordered[:deep]:
            check()
            a,b=[model.expand(fen,views[-1],m) for m in actions]
            if (a is None)!=(b is None):raise ValueError("Root eligibility depends on proposed move")
            live.append(a is not None);raw.append((a,b))
        weights=root_weights(inst,ordered[:deep])
        norm=sum(w for w,valid in zip(weights,live,strict=True) if valid)
        if not norm:return dict(result,reason="no live root")
        for pair,w,valid in zip(raw,weights,live,strict=True):
            check()
            shallow.append([model.board_value(data,w/norm,tab,not hero,cache,Counter()).value
                            for data,tab in zip(pair,groups,strict=True)] if valid else (0.,0.))
        base=mean_live(weights)
        correction=[0.,0.]
        for k,tab in enumerate(groups):
            for (_,last),g in tab.items():
                check()
                correction[k]+=model.deepen(g,last,deadline)-g.shallow
        commit(deep,base,correction)
        for end in range(deep+32,129,32):
            for fen in ordered[end-32:end]:
                check()
                pair=[model.expand(fen,views[-1],m) for m in actions]
                if (pair[0] is None)!=(pair[1] is None):raise ValueError("Root eligibility depends on proposed move")
                live.append(pair[0] is not None)
                scores=[]
                for data in pair:
                    if data is None:scores.append(0.)
                    elif isinstance(data,float):scores.append(data)
                    else:
                        _,opviews,edges=data
                        q=model.response(not hero,opviews,edges,cache)
                        scores.append(sum(.5*(r.prior+p)*r.value for r,p in zip(edges,q,strict=True)))
                shallow.append(scores)
            weights=root_weights(inst,ordered[:end])
            commit(end,mean_live(weights),correction)
        result["reason"]="complete"
    except TimeoutError:
        result["reason"]="deadline"
    result.update(choice=stages[-1]["choice"] if stages else 0,seconds=monotonic()-started)
    return result

