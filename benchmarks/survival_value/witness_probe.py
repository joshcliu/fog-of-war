"""Replay only the release player's recorded observations, interventions and work grants."""
from hashlib import sha256
import json
from pathlib import Path
import random
import resource
import sys
import time

ROOT=Path(__file__).resolve().parents[2]

def run(plan, case_index, arm, native, out):
    sys.path[:0]=[str(native),str(ROOT/'vendor/mit-starter'),str(ROOT)]
    import fow_rust
    import chess
    from benchmarks.survival_value.private_continuation import reconstruct, simulate
    from research.full_menu_player import Player
    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    file=ROOT/plan['cases'][case_index]
    case=json.loads(file.read_text()); white=case['side']=='white'
    enum=fow_rust.BoundedBelief([chess.STARTING_FEN],white,262144,case['seed'])
    if arm=='tracked':enum.enable_witnesses(plan['maxLinks'])
    state=sha256(b'uci-misty-v5').digest()
    model=Player(ROOT/plan['player']) if arm=='tracked' else None
    milestones=[]; elapsed=0.; k=len(case['observations'])-1
    for ply,vis in enumerate(case['observations']):
        if ply:
            before=case['observations'][ply-1]
            own='PNBRQK' if white else 'pnbrqk'
            loss=next((i for i,(a,b) in enumerate(zip(before,vis)) if a in own and b not in own),-1)
            landing=loss if loss>=0 and vis[loss] not in '?-' and vis[loss] not in own else -1
            m=chess.Move.from_uci(case['ownMoves'][str(ply-1)]) if str(ply-1) in case['ownMoves'] else None
            event=(m is not None,(m.from_square,m.to_square,m.promotion or 0) if m else (0,0,0),
                   sum(1<<i for i,c in enumerate(vis) if c!='?'),
                   [sum(1<<i for i,c in enumerate(vis) if c==v) for v in 'PNBRQKpnbrqk'],loss,landing)
            enum.append(*event)
            state=sha256(state+json.dumps(event,separators=(',',':')).encode()).digest()
        work=case['turns'].get(str(ply))
        if work is None:continue
        assert work['digest']==state.hex()
        t=time.perf_counter()
        for grant in work['steps']:
            if grant and not enum.finished():enum.advance(1.,grant)
        elapsed+=time.perf_counter()-t
        size=enum.size()
        rng=random.Random(plan['drawSeed']+case_index*1000+ply)
        indices=rng.sample(range(size), min(size,32 if ply==k else 4))
        fens=enum.get_by_index(indices)
        milestones.append(dict(ply=ply,state=list(enum.stats()),fensHash=sha256(json.dumps(fens).encode()).hexdigest()))
    rec=dict(case=case_index,arm=arm,milestones=milestones,worlds=size,fens=fens,seconds=elapsed,
             archivedWorlds=work['worlds'],seed=case['seed'],actions=case['choices'])
    if arm=='tracked':
        gen=enum.stats()[5]
        t=time.perf_counter()
        try:
            enum.witnesses_by_index(k,gen+1,indices)
        except ValueError: pass
        else: raise AssertionError('accepted stale snapshot')
        paths=enum.witnesses_by_index(k,gen,indices)
        lookup=time.perf_counter()-t
        rec.update(witnessStats=enum.witness_stats(),paths=paths,lookupSeconds=lookup,paired=[])
        # All roots are validated for diagnosis. Only complete paired units before the
        # registered allowance can inform a decision. Report time for the rest separately.
        started=time.perf_counter()
        branches=set()
        complete=sorted(tuple(path) for path in paths if path)
        for left,right in zip(complete,complete[1:]):
            depth=next((i for i,(a,b) in enumerate(zip(left,right)) if a!=b),len(left))
            if depth:branches.add(left[:depth])
        cache={}
        for i,(path,fen) in enumerate(zip(paths,fens)):
            rng=random.Random(plan['rolloutSeed']+case_index*1000+i)
            draws=[rng.random() for _ in range(plan['futurePlies'])]
            context,reason=reconstruct(case,path,fen,cache,branches) if path is not None else (None,'untracked')
            pair=[simulate(context,a,draws,model) for a in case['choices']] if context is not None else None
            rec['paired'].append(dict(pair=pair,reason=reason,elapsed=time.perf_counter()-started+lookup))
        valid=[a['pair'] for a in rec['paired'] if a['pair'] and a['elapsed']<=plan['querySeconds']]
        rec['cachedPrefixes']=len(cache)
        rec['timelyPairs']=len(valid)
        rec['timelyDelta']=sum(p[1]['value']-p[0]['value'] for p in valid)/len(valid) if valid else None
        # Decline if over 25% of the planned panel is missing, including slow work.
        lower=(sum(p[1]['value']-p[0]['value'] for p in valid)-(len(fens)-len(valid)))/len(fens) if fens else -1
        rec['missingMassLower']=lower
        rec['selection']=int(len(valid)>=max(4,(len(fens)*3+3)//4) and lower>plan['minimumAdvantage'])
    rec['peakRssKiB']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with out.open('x') as f:json.dump(rec,f,allow_nan=False)

if __name__=='__main__':
    p,i,arm,native,out=sys.argv[1:]
    run(json.loads(Path(p).read_text()),int(i),arm,Path(native),Path(out))
