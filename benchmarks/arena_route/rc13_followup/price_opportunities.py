"""Measure the scope of the frozen evaluator on already-completed parent games."""
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile


def main(serving, offline, table, fit_path, archives):
    fit = json.loads(fit_path.read_text())['models']['0-0']
    transcript = []; games = defaultdict(set); outcomes = {}
    for archive in archives:
        with tarfile.open(archive) as tar:
            for member in tar:
                if not member.isfile() or not member.name.endswith('.json.gz'): continue
                parts = Path(member.name).parts
                opp = parts[0].split('-')[-1] if len(parts)>1 else 'v10'
                _,pair,color = parts[-1].split('.')[0].split('-')
                name = f'{opp}/{pair}/{color}'
                if name in games[opp]: raise ValueError(name)
                games[opp].add(name)
                game = json.loads(gzip.decompress(tar.extractfile(member).read()))
                outcomes[name] = ('draw' if game['result']=='1/2-1/2' else 'win' if (game['result']=='1-0')==(color=='white') else 'loss')
                frames = game['frames']
                transcript.append(f'GAME {name} {int(color=="black")}')
                for ply,(a,b) in enumerate(zip(frames,frames[1:])):
                    transcript.append(b['move']+' '+a['white' if ply%2==0 else 'black'])
    data='\n'.join(transcript)+'\n'
    def run(args):
        return subprocess.run(args,input=data,text=True,capture_output=True,check=True).stdout.splitlines()
    price={}
    for row in run([serving,table]):
        name,ply,val=row.split();price[name,ply]=float(val)
    counts=defaultdict(lambda:defaultdict(list))
    for row in run([offline,table,'--history']):
        name,ply,group,n,bad,mass,y,*_=row.split()
        if group!='0': continue
        opp=name.split('/')[0]
        frac=min(1-1e-9, int(bad)/int(n))
        z=max(-8,min(8,math.log(frac/(1-frac))))
        p=1/(1+math.exp(-(fit['weights'][0]+fit['weights'][1]*(z-fit['mean'][0])/fit['scale'][0])))
        counts[opp]['all'].append((name,int(y),p))
        if (name,ply) in price:
            counts[opp]['eligible'].append((name,int(y),p,price[name,ply]))
    result={}
    def loss(y,p): return -math.log(p if y else 1-p)
    for opp in counts:
        eligible=counts[opp]['eligible']
        result[opp]=dict(games=len(games[opp]),eligibleGames=len({x[0] for x in eligible}),
            gamesWithOpportunityByActualResult={k:[sum(outcomes[n]==k for n in {x[0] for x in eligible}),sum(outcomes[n]==k for n in games[opp])] for k in ('win','draw','loss')},
            allQuietFatalReplies=sum(x[1] for x in counts[opp]['all']),
            eligiblePositions=len(eligible),realizedEligibleLosses=sum(x[1] for x in eligible),
            sumEstimatedLosses=[sum(x[i] for x in eligible) for i in [2,3]],
            conditionalLogLoss=[sum(loss(x[1],x[i]) for x in eligible)/len(eligible) for i in [2,3]])
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main(*map(Path,sys.argv[1:5]),list(map(Path,sys.argv[5:])))
