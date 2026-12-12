"""Test repeated short private transcripts before the move is played."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
from audit import inspect as prior_rule

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hidden_recapture.study import sources


def square(s):
    return ord(s[0])-97+8*(int(s[1])-1)


def first_warning(views, actions):
    for t,proposed in sorted(actions.items()):
        if t<8 or any(views[t-8+j]!=views[t-4+j] for j in range(4)):
            continue
        seq=[actions[p] for p in range(t-6,t+1,2)]
        if not all(len(m)==4 for m in seq):
            continue
        rev=proposed[2:]+proposed[:2]
        if seq!=[rev,proposed,rev,proposed]:
            continue
        for p,m in zip(range(t-6,t+1,2),seq):
            a,b=square(m[:2]),square(m[2:])
            view=views[p-1]
            if (view[a].lower() not in ('n','b','r','q','k') or view[b]!='-' or
                (view[a].lower()=='k' and abs(a-b)==2)):
                break
        else:
            ours=str.isupper if views[t-1][square(proposed[:2])].isupper() else str.islower
            if len({sum(ours(c) for c in views[p]) for p in range(t-8,t)})==1:
                return t
    return None


def main(archives,public):
    groups=defaultdict(lambda:defaultdict(Counter))
    rows={}
    for panel,slot,color,g in sources(archives,public):
        ident=panel+'/'+slot
        if ident in rows:raise ValueError(('Duplicate game',ident))
        frames=g['frames']
        last=len(frames)-1
        own={i:frames[i]['move'] for i in range(1+int(color=='black'),last+1,2)}
        views=[v[color] for v in frames]
        # first_warning indexes only frames before the proposed action.
        new=first_warning(views,own)
        old=prior_rule(frames,color).get(2)
        if old is not None:old+=1
        positive=last in own and g['reason']=='Threefold repetition'
        rows[ident]=dict(last=last,positive=positive,result=g['result'],color=color,shuttle=new,prior=old)
        for name,p in [('shuttle',new),('prior',old)]:
            outcome=Counter(games=1,positive=int(positive),warnings=int(p is not None),
                            true=int(positive and p==last),false=int(p is not None and (not positive or p!=last)))
            groups[panel][name].update(outcome)
            groups[panel+'-'+color][name].update(outcome)
    if len(rows)!=815:raise ValueError('Incomplete archive')
    rc7=['RC7-v10','RC7-v9','RC7-v8']
    agg={m:sum((groups[p][m] for p in rc7),Counter()) for m in ('shuttle','prior')}
    n,o=agg['shuttle'],agg['prior']
    precision=lambda c:c['true']/max(1,c['warnings'])
    ok=(n['true']>=8 and precision(n)>=.6 and n['true']/max(1,n['positive'])>=.25 and
        all(groups[p]['shuttle']['true'] for p in rc7) and precision(n)>precision(o))
    return dict(advance=bool(ok),pooledRC7=agg,panels=groups,receipts=rows)


if __name__=='__main__':
    dest,public,*archives=map(Path,sys.argv[1:])
    r=main(archives,public)
    with gzip.open(dest,'xt') as f:json.dump(r,f,separators=(',',':'))
    print(r['advance'],r['pooledRC7'],r['panels']['A3-v10'])
