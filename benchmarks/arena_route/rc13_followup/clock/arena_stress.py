"""Replay public v10 turn residuals under another schedule, retaining observed spikes."""
import gzip
import json
from pathlib import Path
import statistics
import sys

from simulator import POLICIES,budget,phase


def main(report_file,archive):
    fitted=json.loads(report_file.read_text()); efficiency=fitted['phasesEfficiency']
    games={}; slow=[]
    versions = {}
    with gzip.open(archive,'rt') as handle:
        for line in handle:
            game=json.loads(line)
            for side,player in game['players'].items():
                if player['name'] != 'Fogitos':
                    continue
                version = player['version']
                census = versions.setdefault(version, {'final': [], 'moves': 0, 'above15': 0, 'longest': None})
                index=int(side=='black'); turns=[]
                frames=game['frames']
                for p in range(index,len(frames)-1,2):
                    a,b=frames[p:p+2];n=len(turns)+1
                    before=a['clocks'][index]; after=b['clocks'][index]
                    spent=before-after+2
                    if spent<0:raise ValueError((game['id'],n,spent))
                    census['moves'] += 1
                    census['above15'] += int(spent > 15)
                    if census['longest'] is None or spent > census['longest']['seconds']:
                        census['longest'] = dict(seconds=spent, game=game['id'], side=side, ownMove=1+(p-index)//2, move=b['move'])
                    if version != 10:
                        continue
                    def nominal(policy,bank):
                        typical=fitted['phases'][phase(n)]['meanSeconds']
                        return typical['belief']+typical['setup']+typical['other']+typical['king']+efficiency[phase(n)]*budget(policy,n,bank,typical['belief'],typical['setup'])
                    turns.append((n,before,after,spent,spent-nominal(POLICIES['stock'],before),b['move']))
                    if spent>15:slow.append(dict(game=game['id'],side=side,ownMove=n,move=b['move'],seconds=spent,bankBefore=before,bankAfter=after))
                if turns:games[game['id'],side]=turns
                census['final'].append(frames[-1]['clocks'][index])
    for census in versions.values():
        final_clocks = census.pop('final')
        census['games'] = len(final_clocks)
        census['medianFinal'] = statistics.median(final_clocks)
    bypolicy={}
    for name,policy in POLICIES.items():
        z=[];failed=[]
        for (key,side),turns in games.items():
            bank=180.;minimum=bank
            for n,actual,nextbank,spent,residual,move in turns:
                typical=fitted['phases'][phase(n)]['meanSeconds']
                estimated=typical['belief']+typical['setup']+typical['king']+typical['other']+efficiency[phase(n)]*budget(policy,n,bank,typical['belief'],typical['setup'])+residual
                bank-=max(0.,estimated);minimum=min(bank,minimum)
                if bank<0:
                    failed.append(dict(game=key,side=side,ownMove=n,shortfall=-bank,observedSeconds=spent));break
                bank+=2
                if name=='stock' and abs(nextbank-bank)>.0001:raise ValueError((key,n,bank,nextbank))
            z.append((bank,minimum))
        bypolicy[name]=dict(games=len(z),timeLosses=failed,medianFinalOfSurvivors=statistics.median(bank for bank,minimum in z if minimum>=0),
            worstBeforeIncrement=min(minimum for _,minimum in z),dippedBelow10=sum(minimum<10 for _,minimum in z))
    print(json.dumps(dict(method="Mechanical stress only. Infer an unallocated cost from each public v10 action at its observed bank after subtracting nominal ordinary cost. Carry that cost into the hypothetical schedule at the same own move. The stock clock reconstructs by construction; the alternate simulations cannot model changed game paths or classify the source of a stall.",
        publicGames=len(games),publicMoves=sum(map(len,games.values())),releaseCensus=versions,slowest=sorted(slow,key=lambda r:-r['seconds']),schedules=bypolicy),indent=2))

if __name__=='__main__':main(*map(Path,sys.argv[1:]))
