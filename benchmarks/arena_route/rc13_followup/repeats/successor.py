"""Predict immediate threefold from historical private successor views before committing."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
import tarfile


def index(square):
    return ord(square[0])-97+8*(int(square[1])-1)


class PrivateRecord:
    def __init__(self,color):
        self.ours=str.isupper if color=='white' else str.islower
        self.seen=defaultdict(Counter)
        self.rights={0,7} if color=='white' else {56,63}
        self.men=16

    def layout(self, view):
        return tuple((q,man) for q,man in enumerate(view) if self.ours(man))

    def historical(self, view):
        self.seen[self.layout(view)][view]+=1

    def propose(self, view, uci):
        before=self.layout(view)
        if len(before)<self.men:
            self.seen.clear()
        self.men=len(before)
        a,b=index(uci[:2]),index(uci[2:4])
        man=view[a]
        if not self.ours(man):
            raise ValueError(('Invalid own observation',uci,view))
        if man.lower()=='k':
            lost_right=bool(self.rights)
            self.rights.clear()
        else:
            lost_right=man.lower()=='r' and a in self.rights
            self.rights.discard(a)
        if man.lower()=='p' or view[b]!='-' or lost_right or (man.lower()=='k' and abs(a-b)==2):
            self.seen.clear()
            return False
        projected=list(view)
        projected[a],projected[b]='-',man
        for old,count in self.seen.get(self.layout(projected),{}).items():
            if count>=2 and all(v=='?' or h=='?' or v==h for v,h in zip(projected,old)):
                return True
        return False


def inspect(frames, color):
    offset=int(color=='black')
    policy=PrivateRecord(color)
    previous=None
    decisions=0
    for p in range(offset,len(frames)-1,2):
        if p:
            policy.historical(frames[p-1][color])
        view=frames[p][color]
        action=frames[p+1]['move']
        if policy.propose(view,action) and previous is None:
            previous=p
        decisions+=1
    return previous,decisions


def add(group,key,game,color,scores,examples):
    frames=game['frames']
    warning,decisions=inspect(frames,color)
    final_ply=len(frames)-2
    closed=game['reason']=='Threefold repetition' and final_ply%2==int(color=='black')
    s=scores[group]
    s['games']+=1
    s['moves']+=decisions
    s['candidateClosedThreefold']+=int(closed)
    if warning is not None:
        hit=closed and final_ply==warning
        s['warnings']+=1
        s['trueAlerts']+=int(hit)
        if not hit:
            outcome='draw' if game['result']=='1/2-1/2' else 'win' if (game['result']=='1-0')==(color=='white') else 'loss'
            s['falseAlertThen_'+outcome]+=1
        examples[group].append(dict(game=key,ownMove=warning//2+1,pliesRemaining=final_ply-warning+1,hit=hit))


def main(paths, public):
    scores=defaultdict(Counter)
    examples=defaultdict(list)
    for path in paths:
        with tarfile.open(path) as archive:
            for member in archive:
                if not member.isfile() or not member.name.endswith('.json.gz'):continue
                p=Path(member.name)
                if len(p.parts)==1:
                    group='A3-v10'
                elif p.parts[0].startswith('attack-confirm-'):
                    group='A3-'+p.parts[0].split('-')[-1]
                elif p.parts[0].startswith('v11rc7-confirm-'):
                    group='RC7-'+p.parts[0].split('-')[-1]
                else:
                    continue
                game=json.loads(gzip.decompress(archive.extractfile(member).read()))
                color='white' if p.name.endswith('-white.json.gz') else 'black'
                add(group,p.name,game,color,scores,examples)
    with gzip.open(public,'rt') as stream:
        for line in stream:
            g=json.loads(line)
            for color,team in g['players'].items():
                if team['name']=='Fogitos' and team['version']==10:
                    add('arena-v10',g['id'],g,color,scores,examples)
    test=sum((s for k,s in scores.items() if k.startswith('RC7-')),Counter())
    field=scores['arena-v10']
    for c in [*scores.values(),test]:
        c['precision']=c['trueAlerts']/c['warnings'] if c['warnings'] else None
        c['recall']=c['trueAlerts']/c['candidateClosedThreefold'] if c['candidateClosedThreefold'] else None
    passed=(test['trueAlerts']>=8 and test['precision']>=.60 and test['recall']>=.25 and
            all(scores['RC7-'+o]['trueAlerts'] for o in ('v10','v9','v8')))
    if field['candidateClosedThreefold']>=5:
        passed=passed and (field['precision'] or 0)>=.5
    return dict(scores=scores,test=test,examples=examples,advance=bool(passed))


if __name__=='__main__':
    print(json.dumps(main(list(map(Path,sys.argv[1:-1])),Path(sys.argv[-1])),indent=2))
