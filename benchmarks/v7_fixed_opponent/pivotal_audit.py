"""Validate the adaptive reply budget against brute-force root comparisons."""
from pathlib import Path
import math
import sys

from research.sampled_solver.finite import Game
from benchmarks.v7_fixed_opponent import pivotal, rollout_audit as audit

ROOT=audit.ROOT
ID='local-v7-pivotal-reply-cost-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def register():
    library=ROOT/'benchmarks/plans/sketch5-sampled-solver-foundation-2026-11-12-v1.json'
    trees=[c['tree'] for c in audit.read(library)['cases']]
    files=[ROOT/f for f in trees]+[library,Path(__file__),Path(pivotal.__file__),ROOT/'research/sampled_solver/finite.py']
    audit.write(PLAN,dict(id=ID,trees=trees,pins={str(f.relative_to(ROOT)):audit.digest(f) for f in files},
        design='Check eight authentic historical Misty search trees as software fixtures. Normalize recorded nonnegative root weights, including zero-weight worlds. In each compare the highest-probability saved root action against each of the next three (stable native order). Fix every later move to its saved strategy. At the first modeled opposing decision compare the saved, modal and uniform reply laws. The algorithm only sees an information-set reply distribution when it queries; the same answer is shared by all worlds and both options at that set. In descending order of the range of weighted action-value differences, resolve sets until the bound certifies the first or second action. Ties within 1e-10 retain the first move. Include pairs with no differentiated reply nodes. Confirm every full choice, exact forced root value difference, and every reported uncertainty interval with an independent tree traversal. At budget exhaustion, report unresolved intervals and keep the original move in playing use.',
        gate='All exact values agree to 1e-8 and every certified decision matches brute force. Compare actual queries with every distinct positive-reach defender information set with children beneath the two moves. Report savings on pairs that need at least one query as well as across all pairs. If all decisions agree and savings exceed 25%, this qualifies for evaluation on private v7 trees. These historical fixtures and fixed laws do not measure strength or the accuracy of a learned or sampled v7 distribution.'))


def run():
    plan=audit.read(PLAN)
    assert all(audit.digest(ROOT/f)==v for f,v in plan['pins'].items())
    OUT.mkdir(exist_ok=False)
    log=[]
    try:
        for idx,source in enumerate(plan['trees']):
            tree=audit.read(ROOT/source)
            # Validate every node, including unreachable zero-mass roots.
            game=Game(tree,[1.]*len(tree['roots']))
            w=tree['weights']
            assert min(w)>=0 and sum(w)>0
            game.weights=[v/sum(w) for v in w]
            profile=game.saved_profile()
            root=str(game.nodes[game.roots[0]]['info'])
            seat,actions=game.infos[root]
            ranked=sorted(range(len(actions)),key=lambda a:-profile[root][a])[:4]
            for other in ranked[1:]:
                first=ranked[0]
                c,terms=pivotal.reply_difference(game,actions[first],actions[other])
                for law in ('native','modal','uniform'):
                    alternate=profile.copy()
                    for info in terms:
                        p=profile[info]
                        top=max(range(len(p)),key=p.__getitem__)
                        if law=='uniform':
                            alternate[info]=[1/len(p)]*len(p)
                        elif law=='modal':
                            alternate[info]=[float(i==top) for i in range(len(p))]
                    estimate=c+sum(sum(p*v for p,v in zip(alternate[g],vs,strict=True)) for g,vs in terms.items())
                    def force(a):
                        return game.value(alternate|{root:[float(j==a) for j in range(len(actions))]})
                    reference=(force(other)-force(first))*(1 if seat else -1)
                    assert abs(reference-estimate)<1e-8
                    result=pivotal.choose(c,terms,alternate.__getitem__)
                    assert result['choice']==int(reference>1e-10)
                    for budget in (0,1,2,len(result['calls'])):
                        capped=pivotal.choose(c,terms,alternate.__getitem__,budget=budget)
                        lo,hi=capped['interval']
                        assert lo-1e-8<=reference<=hi+1e-8 and len(capped['calls'])<=budget
                        assert capped['choice'] is None or capped['choice']==result['choice']
                    log.append(dict(tree=idx,law=law,actions=[actions[first],actions[other]],reference=reference,
                                    groups=len(terms),queries=len(result['calls']),choice=result['choice']))
        audit.write(OUT/'comparisons.json',log)
        needed=[r for r in log if r['queries']]
        total=sum(r['groups'] for r in log)
        calls=sum(r['queries'] for r in log)
        result=dict(protocol=audit.digest(PLAN),trees=len(plan['trees']),comparisons=len(log),allAgree=True,
                    queries=calls,full=total,reduction=1-calls/total,zeroQuery=len(log)-len(needed),
                    withQueries=len(needed),fullOnThose=sum(r['groups'] for r in needed),
                    positiveAlternative=sum(r['choice'] for r in log),passes=calls<.75*total)
        audit.write(OUT/'result.json',result)
        print(result)
    except BaseException as error:
        audit.write(OUT/'failure.json',dict(error=repr(error)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
