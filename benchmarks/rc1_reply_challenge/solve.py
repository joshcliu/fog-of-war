"""Solve the two continuations with one shared policy per private observation history."""
from collections import defaultdict
from math import isclose

ITERATIONS = 128


def normalized(weights):
    total = sum(weights)
    return [x/total for x in weights] if total else [1/len(weights)]*len(weights)


def dot(x,y):
    return sum(a*b for a,b in zip(x,y))


def solve(record):
    rows = record["rows"]
    by_reply, by_own = {}, {}
    reply_roles = defaultdict(set)
    own_branches = defaultdict(int)
    for arm in (0,1):
        assert isclose(sum(r["mass"] for r in rows if r["arm"]==arm),1.,abs_tol=1e-11)
    for r in rows:
        edges = r["edges"]
        if r["reply"] < 0:
            assert not edges and abs(r["static"]) in (0.,1.)
            continue
        menu = tuple(e["move"] for e in edges)
        assert by_reply.setdefault(r["reply"],menu)==menu and 1<=len(menu)<=2
        reply_roles[r["reply"]].add(r["arm"])
        for e in edges:
            v = e["values"]
            assert v and all(-1.000000001<=a<=1.000000001 for a in v)
            if e["own"] >= 0:
                assert by_own.setdefault(e["own"],len(v))==len(v)
                own_branches[e["own"]]+=1
            else:
                assert len(v)==1 and abs(v[0]) in (0.,1.)
    opp_reg = {k:[0.]*len(v) for k,v in by_reply.items()}
    own_reg = {k:[0.]*n for k,n in by_own.items()}
    opp_avg = {k:x[:] for k,x in opp_reg.items()}
    own_avg = {k:x[:] for k,x in own_reg.items()}

    def evaluate(opp,own):
        opp_u = {k:[0.]*len(v) for k,v in by_reply.items()}
        own_u = {k:[0.]*n for k,n in by_own.items()}
        arm_value = [0.,0.]
        for r in rows:
            g,a,w = r["reply"],r["arm"],r["mass"]
            if g < 0:
                arm_value[a] += w*r["static"]
                continue
            for b,e in enumerate(r["edges"]):
                p = opp[g][b]
                h,values = e["own"],e["values"]
                v = values[0] if h<0 else dot(own[h],values)
                arm_value[a] += w*p*v
                opp_u[g][b] -= .5*w*v
                if h>=0:
                    reach=.5*w*p
                    util=own_u[h]
                    for i,val in enumerate(values): util[i]+=reach*val
        return arm_value,opp_u,own_u

    for t in range(1,ITERATIONS+1):
        opp = {k:normalized(v) for k,v in opp_reg.items()}
        own = {k:normalized(v) for k,v in own_reg.items()}
        _,opp_utility,own_utility=evaluate(opp,own)
        for reg,avg,policy,utilities in ((opp_reg,opp_avg,opp,opp_utility),(own_reg,own_avg,own,own_utility)):
            for k,u in utilities.items():
                base=dot(policy[k],u)
                for i,v in enumerate(u):
                    reg[k][i]=max(0.,reg[k][i]+v-base)
                    avg[k][i]+=t*policy[k][i]
    opp = {k:normalized(v) for k,v in opp_avg.items()}
    own = {k:normalized(v) for k,v in own_avg.items()}
    arms,ou,mu=evaluate(opp,own)
    gap=sum(max(u)-dot(opp[g],u) for g,u in ou.items())+sum(max(u)-dot(own[h],u) for h,u in mu.items())
    assert -1e-9<=gap<=2.000000001
    static=[sum(r["mass"]*r["static"] for r in rows if r["arm"]==a) for a in (0,1)]
    quick=[sum(r["mass"]*(r["edges"][0]["quick"] if r["reply"]>=0 else r["static"])
               for r in rows if r["arm"]==a) for a in (0,1)]
    return dict(arms=arms,gap=gap,advantage=arms[1]-arms[0],favorEscape=arms[1]-arms[0]>.03+gap,
                static=static,oneReply=quick,replyGroups=len(opp),sharedAcrossRootMoves=sum(len(v)==2 for v in reply_roles.values()),
                ownGroups=len(own),ownGroupsWithMultiplePaths=sum(n>1 for n in own_branches.values()),
                **{k:record[k] for k in ("seconds","calls","sampleSafe","sampleExposed","worlds","exposed") if k in record})


def contracts():
    # One shared defender decision is worth zero; if it can see our move it wins.
    def terminal(move,v):
        return dict(move=move,own=-1,values=[v],quick=v)
    for reveal in (False,True):
        rows=[dict(arm=a,mass=1.,static=0.,reply=a if reveal else 0,
                   edges=[terminal(str(i),1. if a==i else -1.) for i in (0,1)]) for a in (0,1)]
        r=solve(dict(rows=rows))
        assert max(abs(v-(-1. if reveal else 0.)) for v in r["arms"])<.001
    # The same own view on two hidden boards must induce the same response.
    for reveal in (False,True):
        rows=[dict(arm=a,mass=.5,static=0.,reply=2*a+s,edges=[dict(move="a",quick=0.,
            own=2*a+(s if reveal else 0),values=[1.,-1.] if s else [-1.,1.])])
              for a in (0,1) for s in (0,1)]
        r=solve(dict(rows=rows))
        assert max(abs(v-float(reveal)) for v in r["arms"])<.001
    r=solve(dict(rows=[dict(arm=i,mass=1.,static=float(i),reply=-1,edges=[]) for i in (0,1)]))
    assert r["gap"]==0 and r["favorEscape"]
