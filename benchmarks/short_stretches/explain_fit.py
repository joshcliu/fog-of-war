"""Describe fixed test-set examples after sealing. No model or selection changes."""
from pathlib import Path
import json,sys,math
from collections import defaultdict
from math import exp,log
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves
from benchmarks.short_stretches.proposal import Transcript,features
from benchmarks.short_stretches.portable_net import Portable
from benchmarks.compute_slot import compute_slot
def describe():
    folder=ROOT/'results/sketch5-short-stretch-proposal-2026-11-17-v1'
    plan=json.loads((folder/'protocol.json').read_text());model=Portable(json.loads((folder/'model.json').read_text()))
    rows=[];piece=defaultdict(list)
    for g in plan['games']:
        if g['split']!='test':continue
        r=json.loads((ROOT/g['path']).read_text());hs={s:Transcript() for s in ['white','black']}
        for f in r['frames']:
            for s,h in hs.items():h.append(f[s])
        b=FowBoard()
        for s,u in enumerate(r['moves']):
            side='black' if b.turn else 'white'; h=hs[side]; length=(5,3,1)[(s+g['index'])%3];q=s+length
            if length>1 and q<len(r['frames'])-1:
                cs=[m for m in fow_moves(b) if all(h.views[i][sq]=='?' for sq in (m.from_square,m.to_square) for i in (s,s+1))]
                labels=[m.uci() for m in cs]
                if len(cs)>1 and u in labels:
                    prob=[]
                    for t in [s+1,q]:
                        logits=model.scores([features(b,m,h,s,t) for m in cs]);hi=max(logits);vals=[exp(v-hi) for v in logits]; prob.append([v/sum(vals) for v in vals])
                    i=labels.index(u);full=prob[1];short=prob[0]; gain=log(full[i]/short[i]);pc=b.piece_at(cs[i].from_square).symbol().upper()
                    piece[pc].append(gain)
                    sq=cs[i].to_square
                    rows.append(dict(index=g['index'],side=side,hiddenMovePly=s+1,hiddenMove=u,queryPly=q,destinationAtQuery=h.views[q][sq],firstVisibleAt=next((i for i in range(s+2,q+1) if h.views[i][sq]!='?'),None),legalHiddenChoices=len(cs),probabilityBefore=short[i],probabilityAfter=full[i],gain=gain))
            b.push_uci(u)
    candidates=[r for r in rows if r['legalHiddenChoices']>=5 and r['firstVisibleAt'] and r['probabilityBefore']<.35 and r['probabilityAfter']>.6]
    candidates.sort(key=lambda r:(r['index'],r['hiddenMovePly']))
    buckets={}
    for key,sub in [('destinationRevealed',[r for r in rows if r['firstVisibleAt']]),('destinationStayedHidden',[r for r in rows if not r['firstVisibleAt']])]:
        gains=[r['gain'] for r in sub]
        buckets[key]=dict(n=len(sub),meanNatsGain=sum(gains)/max(1,len(gains)),probabilityMultiplier=exp(sum(gains)/max(1,len(gains))))
    return dict(hiddenMoves=len(rows),descriptiveBuckets=buckets,byPiece={k:{'n':len(v),'meanNatsGain':sum(v)/len(v)} for k,v in piece.items()},firstChronologicalExamples=candidates[:4])
if __name__=='__main__':
    with compute_slot('explain the sealed model on its original held-out trajectories'):
        v=describe();dest=ROOT/'results/local-short-stretch-fit-description-2026-11-17-v1.json'
        with dest.open('x') as f:json.dump(v,f,indent=2)
        print(json.dumps(v))
