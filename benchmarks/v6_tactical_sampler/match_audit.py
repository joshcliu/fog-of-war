"""Independently reconcile the completed match cells, clocks and sampler activation."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys


def read(p):return json.loads(p.read_text())
def traces(p):return [json.loads(s) for s in gzip.open(p,'rt')] if p.exists() else []

def main(root):
    plan=read(root/'protocol.json')
    aggregate={}
    for stage,pairs in (('safety',2),('match',plan['pairs'])):
        arms={}
        outcomes={}
        for arm in plan['arms']:
            counts=Counter();durations=[];seeds=set();loss_sources=Counter();moves=[]
            for specpath in sorted((root/stage).glob('*/spec.json')):
                spec=read(specpath)
                if spec['arm']!=arm:continue
                d=specpath.parent;score=read(d/'score.json');receipt=read(d/'receipt.json')
                game=json.loads(gzip.decompress((d/'replay.json.gz').read_bytes()))
                assert receipt['clock']==plan['safetyClock' if stage=='safety' else 'clock']
                assert score['forfeit']==game.get('failedSide')
                seat=spec['color']
                side=0 if seat=='white' else 1
                points={'1-0':float(side==0),'0-1':float(side==1),'1/2-1/2':.5}[game['result']]
                assert score['points']==points
                pair=(spec['seed'],seat);assert pair not in seeds;seeds.add(pair)
                outcomes.setdefault(pair,{})[arm]=points
                rows=traces(d/(seat+'.jsonl.gz'));op=traces(d/(('white','black')[1-side]+'.jsonl.gz'))
                searched=[r for r in rows if r['decisionSource']=='search']
                assert all(r.get('tacticalSwaps',0)==0 for r in op)
                if arm=='current':assert all(r['tacticalSwaps']==0 for r in searched)
                if points==0 and rows:loss_sources[rows[-1]['decisionSource']]+=1
                changed=[r for r in searched if r['tacticalSwaps']>0]
                counts.update(dict(played=1,points=points,forfeits=bool(game.get('failedSide')),
                    gamesWithSwaps=bool(changed),moves=len(rows),search=len(searched),
                    active=sum(r['sampleCandidates']>0 for r in searched),changed=len(changed),
                    swaps=sum(r['tacticalSwaps'] for r in changed),
                    expired=sum(r['samplerExpired'] for r in searched)))
                durations.extend(r['samplerSeconds'] for r in searched if r['sampleCandidates']>0)
                if changed:moves.append(dict(id=spec['id'],points=points,firstSeq=changed[0]['decision'],
                    firstMove=changed[0]['move'],changed=len(changed),swaps=sum(r['tacticalSwaps'] for r in changed)))
            assert len(seeds)==2*pairs
            ordered=sorted(durations)
            arms[arm]=dict(totals=dict(counts),finalSourceInLosses=dict(loss_sources),activeGames=moves,
                    scoredMedianMs=statistics.median(durations)*1000 if durations else None,
                    scoredP95Ms=ordered[min(len(ordered)-1,int(.95*len(ordered)))]*1000 if ordered else None)
        changes=Counter()
        for scores in outcomes.values():
            d=scores['tactical']-scores['current'];changes['better' if d>0 else 'worse' if d<0 else 'equal']+=1
        aggregate[stage]=dict(arms=arms,matchedSeatOutcomes=dict(changes))
    (root/'independent-audit.json').write_text(json.dumps(aggregate,indent=2)+'\n')

if __name__=='__main__':main(Path(sys.argv[1]))
