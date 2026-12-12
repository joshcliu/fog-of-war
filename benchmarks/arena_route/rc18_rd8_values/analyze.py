"""Report case-level contingency of Rd8 versus the separately sealed private alternative."""
import collections,hashlib,json,math,sys
from pathlib import Path

def normalize(states,key):
    s=sum(v[key] for v in states)
    assert s>0
    for v in states:v[key]/=s

def compare(folder,old):
    d=json.loads((folder/'decision.json').read_text())
    raw=(folder/'values.tsv').read_text().splitlines()
    roots={}; actions={}
    for ln in raw:
        tag,*f=ln.split('\t')
        if tag=='action':
            actions[f[0]]=dict(zip(('utility','cfValue','policy','cumulativeRegret','predictionError'),map(float,f[1:])))
            continue
        k=int(f[0]);v=f[1:]
        if tag=='root':
            fen,prior,reach,own,opp,fresh,dep=v
            assert k not in roots
            roots[k]=dict(fen=fen,prior=float(prior),reach=float(reach),ownHistory=own,oppHistory=opp,
                          fresh=bool(int(fresh)),depth=int(dep),trail=[],moves={})
        elif tag=='trail':roots[k]['trail'].append(dict(depth=int(v[0]),fen=v[1]))
        elif tag=='cell':
            a,leaf,backed,terminal,branches=v
            roots[k]['moves'][a]=dict(leaf=float(leaf),backed=float(backed),terminal=bool(int(terminal)),children=int(branches),responses=[])
        elif tag=='response':
            a,b,prob,leaf,backed,terminal,n=v
            roots[k]['moves'][a]['responses'].append(dict(move=b,policy=float(prob),leaf=float(leaf),backed=float(backed),terminal=bool(int(terminal)),children=int(n)))
    boards=list(roots.values())
    normalize(boards,'prior');normalize(boards,'reach')
    for v in boards:
        assert len(v['moves'])==len(actions)
        assert len(v['trail'])==v['depth']+1 and v['fen']==v['trail'][0]['fen']
    original=[row.split('\t') for row in old.read_text().splitlines()]
    prior={v[4]:float(v[2]) for v in original if v[0]=='root'}
    reach={v[4]:float(v[3]) for v in original if v[0]=='root'}
    hazards={next(v[4] for v in original if v[:2]==['root',r[1]]) for r in original if r[0]=='reply' and r[2]=='c8d8'}
    assert len(boards)==len(prior)==14 and len(hazards)==2
    for v in boards:
        v['archivedPrior']=prior[v['fen']]/sum(prior.values());v['archivedReach']=reach[v['fen']]/sum(reach.values())
        v['rookOnC8']=v['fen'] in hazards
    sums={}
    for name in ['all','rookOnC8','other12']:
        sub=[v for v in boards if name=='all' or (v['rookOnC8']==(name=='rookOnC8'))]
        by_weight={}
        for w in ('prior','reach','archivedPrior','archivedReach'):
            m=sum(v[w] for v in sub)
            if not m:continue
            by_weight[w]=dict(mass=m)
            for av in ('d7d8',d['alternative']):
                for f in ('leaf','backed'):
                    by_weight[w][av+'_'+f]=sum(v[w]*v['moves'][av][f] for v in sub)/m
            by_weight[w]['differenceBacked']=by_weight[w]['d7d8_backed']-by_weight[w][d['alternative']+'_backed']
        sums[name]=dict(boards=len(sub),individualRd8Higher=sum(v['moves']['d7d8']['backed']>v['moves'][d['alternative']]['backed'] for v in sub),conditional=by_weight)
    simplified=[]
    for v in boards:
        z={k:v[k] for k in ['fen','rookOnC8','prior','reach','archivedPrior','archivedReach','ownHistory','oppHistory','fresh','depth','trail']}
        for a in ['d7d8',d['alternative']]:
            c=v['moves'][a];z[a]={k:c[k] for k in ('backed','leaf','terminal','children')}
            z[a]['positiveReplies']=[x for x in c['responses'] if x['policy']>0]
            z[a]['nonterminalReplies']=[x for x in c['responses'] if not x['terminal']]
        simplified.append(z)
    aset=sorted(actions,key=lambda a:(-actions[a]['utility'],a))
    return dict(outcomesUsed=False,chosen=d['chosen'],alternative=d['alternative'],fullArchiveTraceEqual=d['priorTraceFullMatch'],
                sourcePrivateSHA256=json.loads((folder/'start.json').read_text())['privateSHA256'],
                ranked=[dict(uci=a,**actions[a]) for a in aset],summary=sums,boards=simplified)
if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
