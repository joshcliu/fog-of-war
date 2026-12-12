"""Seal an independent adaptive-width experiment after the first preview saturated."""
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path
import chess
from build import ROOT, HERE, engine
from benchmarks.v7_parent_priority.register import choose, file_hash

PARENT='sketch5-v7-group-scheduler-overnight-2026-11-23-v1'
ID='sketch5-v7-streaming-group-scheduler-2026-11-23-v1'
PLANS=ROOT/'benchmarks/plans'
def cases():
    native,other=defaultdict(list),defaultdict(list)
    for study,ordinary in (('sketch5-v7-opening-credit-field-2026-11-22-v1','ordinary'),('sketch5-v7-compiled-view-field-2026-11-22-v2','off'),('sketch5-v7-private-reply-expansion-2026-11-22-v1','ordinary')):
        for f in sorted((ROOT/'results'/study/'match').glob('*/spec.json')):
            spec=json.loads(f.read_bytes())
            if spec['arm']!=ordinary:continue
            side=spec['color']; trace=f.with_name(side+'.jsonl.gz')
            if not trace.exists():continue
            with gzip.open(trace,'rt') as stream:turns=list(map(json.loads,stream))
            options=[i for i in range(15,min(55,len(turns)-2)) if turns[i-1].get('positions',0)>=65536 and turns[i-1].get('overflowUpdates')==0
                and all(t.get('decisionSource')=='search' and t.get('reserveAttempts')==0 for t in turns[i-1:i+2])]
            if not options:continue
            i=max(options,key=lambda j:turns[j-1]['positions'])
            replay=f.with_name('replay.json.gz')
            with gzip.open(replay,'rt') as stream:frames=json.load(stream)['frames']
            op=tuple(x['move'] for x in frames[1:5])
            dst=other if spec['opponent'] in ('v4','capture-baseline') else native
            dst[op].append(dict(folder=str(f.parent.relative_to(ROOT)),side=side,turn=i+1,seed=spec[side+'Seed'],
                opponent=spec['opponent'],priorPositions=turns[i-1]['positions'],expected=turns[i]['positions'],
                expectedNext=turns[i+1]['positions'],historicalSeconds=turns[i]['beliefSeconds'],
                replaySha=file_hash(replay),traceSha=file_hash(trace),specSha=file_hash(f)))
    return native,other

def main():
    p=json.loads((PLANS/(PARENT+'.json')).read_bytes());p['previousStudy']='results/'+PARENT
    dest=PLANS/(ID+'.json'); used=set()
    for path in [*PLANS.glob('*.json'),ROOT/'benchmarks/v7_belief_tail/match-200-protocol.json']:
        if path==dest:continue
        d=json.loads(path.read_bytes())
        if not isinstance(d,dict):continue
        for k,ls in d.items():
            if 'openings' in k.lower() and isinstance(ls,list):
                used.update(tuple(x[:4]) for x in ls if isinstance(x,list) and all(isinstance(z,str) for z in x))
        for k in ('cohorts','panels','training','diagnostic'):
            bins=d.get(k,[])
            for panel in (bins.values() if isinstance(bins,dict) else [bins]):
                if isinstance(panel,list):used.update(tuple(c['opening']) for c in panel if isinstance(c,dict) and 'opening' in c)
    native,other=cases()
    p['diagnostic']=choose(other,8,used)+choose(native,8,used)
    rng=random.Random(3556100001)
    for k,num in [('safety',4),('screen',25),('confirm',50),('field',16),('replication',16)]:
        new=[]
        while len(new)<num:
            board=chess.Board();line=[]
            for _ in range(4):
                options=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                        and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                        and (board.piece_type_at(m.from_square)!=chess.PAWN or 0<chess.square_file(m.from_square)<7))
                u=rng.choice(options);line.append(u);board.push_uci(u)
            if tuple(line) not in used:used.add(tuple(line));new.append(line)
        p[k+'Openings']=new;p[k+'Seed']+=63000000
    for n in ('stream_study.py','register_stream.py','stream.inc','witness.inc'):
        path=HERE/n;p['hashes'][str(path.relative_to(ROOT))]=engine.digest(path)
    for n in ('model.hpp','model.json'):
        f=ROOT/p['previousStudy']/n;p['remoteHashes'][str(f.relative_to(ROOT))]=engine.digest(f)
    p.update(id=ID,output='results/'+ID,bootstrapSeed=3556001000,probeSeed=3556001500,
        hypothesis='Under the same real 12ms deadline, survey new predecessor pages immediately after exploring a quarter of each page; retain the rest for full reconciliation. Test whether group ordering exposes truer opponent replies for search than uniform work at the same elapsed time.',
        fit='Use the previously frozen group table unchanged. The previous three methods all finished on 16/16 diagnostic cases. Those cases and all their training and playing openings are excluded from the new validation and games.',
        policy='Stream a random coprime-stride traversal of the actual pool in 256-parent pages. Explore a quarter of each page before surveying another. If all pages are surveyed, spend any remaining time on deferred parents. Every parent remains available to the independent canonical filter. Only learned group priorities, exact-geometry weights or uniform selection vary. All arms charge the full 12ms timer including survey/group sorting. The real FEN is reconstructed only for an offline audit after sealing the candidate selections.',
        gates='16 fresh histories, 8 other-family and 8 native. For an ordered arm to enter live safety require different actual selected-board fingerprints vs uniform on >=8 histories, >=32 exact children on >=12, no more than one lost current attack profile, next profile or followed nonempty pool, and p95 <=30ms. For each possible own move compare exact immediately king-capturing replies (including origin square) in the sample vs referee board: require no fewer total correct witnesses and positive mean paired utility gain vs uniform, utility=(true-positive witnesses - 0.1 false witnesses)/max(1,true witnesses). Include uniform as a playing control only if some ordered arm passes. The 50-game selection, 100-game confirmation and both independent field rules are identical to the first preregistered study; new seeds and openings throughout.',
        checkpoints='Stage-specific research builds. An offline failure cannot advance to strength games. Frozen v7 remains the official checkpoint.')
    body=json.dumps(p,indent=2)+'\n'
    if dest.exists():assert dest.read_text()==body
    else:dest.write_text(body)
    print([(x['opponent'],x['turn']) for x in p['diagnostic']])

if __name__=='__main__':main()
