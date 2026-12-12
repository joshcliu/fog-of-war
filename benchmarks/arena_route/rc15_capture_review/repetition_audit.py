"""Evaluate a player-private repeat detector, with referee labels only after enrollment."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

POINTS=dict(p=1,n=3,b=3,r=5,q=9,k=0)
def square(name):
    return 8*(int(name[1])-1)+ord(name[0])-ord('a')


def survey(game,color):
    white=color=='white'
    frames=game['frames']
    seen=set()
    enemy_material=39
    prev=None
    alerts={}
    for i in range(0 if white else 1,len(frames)-1,2):
        private=frames[i][color]
        own=Counter(p.lower() for p in private if p.isalpha() and p.isupper()==white)
        if own!=prev:
            seen.clear()
        prev=own
        move=frames[i+1]['move']
        source,target=square(move[:2]),square(move[2:4])
        man,victim=private[source].lower(),private[target].lower()
        assert man in POINTS and victim!='?'
        captured=victim in POINTS
        if captured:
            enemy_material-=POINTS[victim]
        elif man=='p' and source%8!=target%8:
            enemy_material-=1
        if captured or man=='p':
            seen.clear()
            continue
        key=(private,move)
        if key in seen:
            estimate=sum(POINTS[p]*n for p,n in own.items())-enemy_material
            for trigger,eligible in [('any',True),('ahead',estimate>=1)]:
                if eligible and trigger not in alerts:
                    truth=frames[i]['board']
                    margin=sum(POINTS.get(p.lower(),0)*(1 if p.isupper()==white else -1) for p in truth)
                    alerts[trigger]=dict(ply=i,privateMargin=estimate,actualMargin=margin,
                        promptDraw=game['reason']=='Threefold repetition' and len(frames)-1-i<=12,
                        points=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==white))
        seen.add(key)
    return alerts


def run(root):
    entries=[]
    for line in (root/'field/verified.jsonl').read_text().splitlines():
        r=json.loads(line);op=r['panel'];c=r['color']
        if r['arm']!='R12stock' or op not in ('v9-rc3','v8-rc2'):continue
        p=root/'field'/op/'games'/f"R12stock-{r['pair']:03}-{c}.json.gz"
        data=p.read_bytes()
        assert hashlib.sha256(data).hexdigest()==r['replaySHA256']
        g=json.loads(gzip.decompress(data));assert g[c]=='R12stock' and g['result']==r['result']
        entries.append(dict(op=op,color=c,pair=r['pair'],alerts=survey(g,c)))
    assert {(e['op'],e['color'],e['pair']) for e in entries}=={(o,c,p) for o in ('v8-rc2','v9-rc3') for c in ('white','black') for p in range(50)} and len(entries)==200
    counts={}
    for trigger in ('any','ahead'):
        cohort=[(e,e['alerts'][trigger]) for e in entries if trigger in e['alerts']]
        counts[trigger]=dict(n=len(cohort),opponents=dict(Counter(e['op'] for e,_ in cohort)),
            actualLeads=sum(a['actualMargin']>=1 for _,a in cohort),
            promptDraws=sum(a['promptDraw'] for _,a in cohort),points=sum(a['points'] for _,a in cohort))
    h=counts['ahead']
    gate=h['n']>=12 and all(h['opponents'].get(o,0)>=3 for o in ('v8-rc2','v9-rc3')) and h['actualLeads']>=.8*h['n'] and h['promptDraws']>=.3*h['n']
    return dict(games=len(entries),counts=counts,advanced=gate,entries=entries)


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
