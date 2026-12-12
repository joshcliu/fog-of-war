"""Read completed private v7 trees and check an anytime decision certificate."""
from pathlib import Path
import math
import sys
import time

from research.sampled_solver.finite import Game
from benchmarks.v7_fixed_opponent import pivotal, pivotal_audit as proof, study as source

ROOT=source.ROOT
ID='local-v7-pivotal-private-trees-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
read,write,digest=proof.audit.read,proof.audit.write,proof.audit.digest


def register():
    plan=read(source.PLAN)
    files=[Path(__file__),Path(source.__file__),Path(pivotal.__file__),proof.OUT/'result.json',source.PLAN,
           ROOT/'research/sampled_solver/finite.py']
    assert not (source.OUT/'sealed.json').exists()
    write(PLAN,dict(id=ID,parent=plan['id'],pins={str(f.relative_to(ROOT)):digest(f) for f in files},
        protocol='All 32 pre-enrolled private decisions of the frozen parent diagnostic, two prespecified UCI candidates each. Wait outside the compute lock for its final immutable result. Verify every decision and tree against the sealed parent list. Keep the saved strategy for every continuation after the first defending move. At each expanded initial opposing information set treat the fixed v7-commit projection as a full known distribution only after a query; preserve unsupported leaves. Values and comparison are from the acting side. Independently compute both full forced-action values by traversing every root. Verify each bounded decision and interval at zero, one, two, four and uncapped query budgets. An unresolved comparison would publish the prespecified original move. No timeout-based alteration of the parent. No replay outcomes or strength games in this follow-up.',
        gate='At least 16 scheduled decisions with at least one expanded opposing information set, no disagreement or interval violation at any tested budget, and at least 25% fewer total queries than the exhaustive distinct-infoset comparator. Report cases with missing support, zero queries, alternatives, and certificates after four queries. These proxy distributions measure structure only. A pass earns testing with independent samples of the real target under same-cost conditions. A terminal failure of the parent stops this follow-up.'))


def run():
    plan=read(PLAN)
    assert all(digest(ROOT/k)==v for k,v in plan['pins'].items())
    parent=read(source.PLAN)
    assert parent['id']==plan['parent']
    while not (source.OUT/'result.json').is_file():
        if (source.OUT/'failure.json').is_file():
            OUT.mkdir(exist_ok=False)
            write(OUT/'stopped.json',dict(reason='parent failure',receipt=digest(source.OUT/'failure.json')))
            return
        time.sleep(30)
    with source.native.compute_slot(ID):
        OUT.mkdir(exist_ok=False)
        try:
            result=read(source.OUT/'result.json')
            assert result['sealed']==digest(source.OUT/'sealed.json')
            decisions=read(source.OUT/'sealed.json')
            assert len(decisions)==len(parent['cases'])==32
            rows=[]
            for row,case in zip(decisions,parent['cases'],strict=True):
                assert row['index']==case['index']
                if row['status']!='scored':
                    rows.append(dict(index=case['index'],supported=False,reason=row['status']))
                    continue
                path=source.OUT/f"tree-{case['index']}.json.gz"
                assert digest(path)==row['tree']
                tree=read(path)
                game=Game(tree)
                first,second=row['moves']
                offset,terms=pivotal.reply_difference(game,first,second)
                profile=game.saved_profile()
                for info in terms:
                    updated=game.nodes[game.members[info][0]]['updates']
                    profile[info]=source.project(profile[info],updated,parent['rate'])
                root=str(game.nodes[game.roots[0]]['info'])
                own,actions=game.infos[root]
                assert own==(case['side']==0)
                def forced(move):
                    return game.value(profile|{root:[float(m==move) for m in actions]})
                delta=(forced(second)-forced(first))*(1 if own else -1)
                certificate=pivotal.choose(offset,terms,profile.__getitem__)
                assert abs(offset+sum(sum(a*b for a,b in zip(coeff,profile[g],strict=True))
                           for g,coeff in terms.items())-delta)<1e-8
                record=dict(index=case['index'],supported=True,side=case['side'],
                            full=len(terms),queries=len(certificate['calls']),choice=certificate['choice'],delta=delta,caps={})
                for cap in (0,1,2,4,len(terms)):
                    partial=pivotal.choose(offset,terms,profile.__getitem__,budget=cap)
                    lo,hi=partial['interval']
                    assert lo-1e-8<=delta<=hi+1e-8 and len(partial['calls'])<=cap
                    assert partial['choice'] is None or partial['choice']==int(delta>1e-10)
                    record['caps'][str(cap)]=partial['choice']
                assert certificate['choice']==int(delta>1e-10)
                rows.append(record)
            write(OUT/'decisions.json',rows)
            valid=[r for r in rows if r['supported']]
            full=sum(r['full'] for r in valid)
            used=sum(r['queries'] for r in valid)
            compared=sum(r['full']>0 for r in valid)
            write(OUT/'result.json',dict(protocol=digest(PLAN),sealed=result['sealed'],origins=len(rows),supported=len(valid),
                expandedOrigins=compared,totalDistinct=full,used=used,zeroQuery=sum(r['queries']==0 for r in valid),
                certifiedWithinFour=sum(r['caps']['4'] is not None for r in valid),
                alternative=sum(r['choice'] for r in valid),passes=compared>=16 and full>0 and used<=.75*full))
        except BaseException as exc:
            write(OUT/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
