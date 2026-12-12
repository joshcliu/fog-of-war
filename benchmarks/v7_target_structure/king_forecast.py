"""Can a player forecast v7's next king destination before choosing its move?"""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
from statistics import mean
import sys

import numpy as np

from benchmarks.v7_target_structure import twin_histories as archive


ROOT = archive.ROOT
ID = 'local-v7-private-king-forecast-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
SIDES = ('white','black')
STAY = 64
EPS = .01
PHASE_ENDS = (8,16,32)


def phase(turn):
    return sum(turn>end for end in PHASE_ENDS)


def register():
    parent = json.loads(archive.OUTPUT.read_bytes())
    blocks = defaultdict(list)
    families = set()
    for name in parent['pins']:
        path = ROOT/name
        if path.name != 'spec.json':
            continue
        spec = json.loads(path.read_bytes())
        families.add(tuple(spec['opening'][:2]))
        blocks[spec['seed']].append(path)
    assert len(blocks)==300 and all(len(v)==2 for v in blocks.values())
    train = [sorted(v)[i%2] for i,(_,v) in enumerate(sorted(blocks.items()))]
    test_archive = ROOT/'results/sketch5-v7-overnight-field-2026-11-24-v3'
    groups = defaultdict(list)
    for path in sorted((test_archive/'replicate').glob('v7-*-v7-*/spec.json')):
        spec = json.loads(path.read_bytes())
        family = tuple(spec['opening'][:2])
        if family in families or not path.with_name('replay.json.gz').is_file():
            continue
        assert spec['mode']==spec['opponent']=='v7' and spec['arm']=='ordinary'
        groups[family].append(path)
    ordered = sorted(groups,key=lambda f:hashlib.sha256(('king-forecast-v1/'+' '.join(f)).encode()).digest())
    assert len(ordered)==30
    pins = {str(f.relative_to(ROOT)):archive.digest(f) for f in
            (Path(__file__).resolve(), archive.OUTPUT, test_archive/'protocol.json')}
    cohorts = {'train':train, 'validation':[f for k in ordered[:10] for f in groups[k]],
               'test':[f for k in ordered[10:] for f in groups[k]]}
    for paths in cohorts.values():
        for path in paths:
            for f in (path,path.with_name('replay.json.gz')):
                pins[str(f.relative_to(ROOT))]=archive.digest(f)
    archive.write(PLAN, dict(id=ID,pins=pins,splits={k:[str(p.relative_to(ROOT)) for p in paths]
        for k,paths in cohorts.items()},question='Before our own move, can a history filter using the actual rate and direction of v7 king steps predict its next king destination better than uniform weighting of all supported king origins?',
        law='Fit a king stay-or-step transition table on 300 archived timed v7 self-play games, one per paired seed. Pool the colors by flipping ranks for Black. Separate own turns 1–8, 9–16, 17–32 and 33 onward. At each square use 16 pseudo-observations from its phase-wide distribution of normalized move directions, with a half-count per direction, pruning geometrically impossible directions. Use move labels from free plies only. No outcome, hidden piece, future frame or opponent input enters a playing forecast.',
        comparison='Both arms condition on identical own sights, start position, castle geometry and visible evidence that a nonking moved. Both use the same fixed target transition law to predict its next move. One filters the path weights through the complete history; the other reweights all still feasible origins uniformly at prediction. Before every free own move seal the 65-label probability distributions for no king step and 64 destinations. Pool observations by seed and opening family. Opponent replies never include an assumed known enemy king in either input.',
        selection='No fit or tuning on validation or test. Validation requires positive mean paired family gain for both total log loss and destination log loss conditional on a king step. Test opens only after validation passes. Test requires at least 100 king steps, 0.05 nats better on conditional destination, positive lower bound on its 95% paired family interval, positive overall log-loss gain and no loss of top-four hit rate on actual steps. All metrics include a common 1% uniform floor. A pass qualifies a private targeting feature for timed interventions; predictive accuracy alone does not establish game strength. Stop on worker or integrity failure.',
        source='Linux archive, locally graded. Own turn forecasts use neither our candidate move nor its resulting observation. Use only to compare attacks that preserve modeled defender input until tested otherwise. Each game contributes both seats. Exclude positions whose reply never occurred after predictions have been sealed.',
        split='All 122 training first-two-ply families are excluded from validation and test by their prescribed opening. The 30 remaining families are hash-split 10/20. Group both sides, all seeds and paired repetitions by family. Protocol protects test labels for this study; archived matches have been used in other research.',bootstrap=3528081001))


DELTAS = ((0,0),(-1,-1),(0,-1),(1,-1),(-1,0),(1,0),(-1,1),(0,1),(1,1),(-2,0),(2,0))
VALID = np.zeros((64,len(DELTAS)), dtype=bool)
DEST = np.full((64,len(DELTAS)), -1, dtype=int)
for sq in range(64):
    for d,(dx,dy) in enumerate(DELTAS):
        file, rank = sq%8+dx, sq//8+dy
        if 0<=file<8 and 0<=rank<8 and (abs(dx)<2 or sq==4):
            VALID[sq,d]=True
            DEST[sq,d]=8*rank+file


def load_game(rel):
    spec = json.loads((ROOT/rel).read_bytes())
    with gzip.open((ROOT/rel).with_name('replay.json.gz'),'rt') as f:
        game = json.load(f)
    assert game['white']==game['black']=='v7' and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
    assert spec['opening']==[f['move'] for f in game['frames'][1:len(spec['opening'])+1]]
    return spec,game['frames']


def fit(paths):
    counts = np.zeros((4,64,len(DELTAS)), dtype=int)
    for rel in paths:
        spec, frames = load_game(rel)
        for ply in range(len(spec['opening'])+1,len(frames)):
            black = ply%2==0
            piece, flip = ('k',56) if black else ('K',0)
            start = frames[ply-1]['board'].index(piece)^flip
            end = frames[ply]['board'].index(piece)^flip
            direction = DELTAS.index((end%8-start%8, end//8-start//8))
            assert DEST[start,direction]==end
            counts[phase((ply+1)//2),start,direction] += 1
    base = (counts.sum(axis=1) + .5)[:,None,:]*VALID
    base /= base.sum(axis=2,keepdims=True)
    weights = counts+16*base
    return weights/weights.sum(axis=2,keepdims=True)


def matrices(weights):
    # Stay, the two castle displacements, and ordinary king steps remain
    # separate so an observed rook movement cannot rule out legal castling.
    out = np.zeros((4,3,64,64))
    for origin,d in zip(*np.nonzero(VALID)):
        category = 0 if d==0 else 1 if d>=9 else 2
        out[:,category,origin,DEST[origin,d]] = weights[:,origin,d]
    return out


def forecasts(views, attacker, skip, trans):
    """Consumes only the attacker's private observation stream and the scripted prefix length."""
    defender_black = attacker=='white'
    symbol = 'k' if defender_black else 'K'
    defenders = 'pnbrq' if defender_black else 'PNBRQ'
    flip = 56 if defender_black else 0
    squares = np.arange(64)^flip
    belief = np.zeros(64)
    belief[4] = 1.
    all_trans = trans.sum(axis=1)
    earlier = None
    for ply,now in enumerate(views):
        if ply and (ply%2==0)==defender_black:
            k=phase((ply+1)//2)
            changed={ch for a,b in zip(earlier,now) if a!='?' and b!='?' and a!=b
                     for ch in (a,b) if ch in defenders}
            if not changed:
                matrix=all_trans[k]
            elif changed<={('r' if defender_black else 'R')}:
                matrix=trans[k,0]+trans[k,1]
            else:
                matrix=trans[k,0]
            belief = belief @ matrix
        if symbol in now:
            sq=now.index(symbol)^flip
            assert now.count(symbol)==1 and belief[sq]>0
            belief.fill(0.)
            belief[sq]=1.
        else:
            belief *= np.frombuffer(now.encode('ascii'),dtype='S1')[squares]==b'?'
            assert belief.sum()>0
            belief /= belief.sum()
        earlier=now
        if ply<skip or ((ply%2==0)!=(attacker=='white')):
            continue
        # The opponent's next action follows our candidate move at ply+1.
        k=phase((ply+3)//2)
        flat=(belief>0).astype(float)
        flat/=flat.sum()
        predictions=[]
        for origin in (flat,belief):
            target=np.zeros(65)
            target[squares]=origin @ (trans[k,1]+trans[k,2])
            target[STAY]=origin @ np.diag(trans[k,0])
            assert np.isclose(target.sum(),1.) and np.all(target>=0)
            predictions.append(target)
        yield ply,predictions


def save_predictions(paths,trans,split):
    games=[]
    for i,rel in enumerate(paths):
        spec,frames=load_game(rel)
        for side in SIDES:
            rows=list(forecasts([f[side] for f in frames],side,len(spec['opening']),trans))
            dest=OUT/f'{split}-{i}-{side}.npz'
            assert not dest.exists()
            np.savez_compressed(dest,ply=np.asarray([p for p,_ in rows]),
                                probs=np.asarray([probs for _,probs in rows]).reshape((-1,2,65)))
            games.append(dict(path=rel, seat=side, file=dest.name, hash=archive.digest(dest),
                              family=' '.join(spec['opening'][:2]), seed=spec['seed']))
    archive.write(OUT/(split+'-sealed.json'),games)
    return games


def grade(games, bootstrap):
    totals=defaultdict(list)
    missed=0
    for g in games:
        _,frames=load_game(g['path'])
        f=OUT/g['file']
        assert archive.digest(f)==g['hash']
        with np.load(f) as data:
            for ply,p in zip(data['ply'],data['probs'],strict=True):
                if ply+2>=len(frames):
                    missed+=1
                    continue
                symbol='k' if g['seat']=='white' else 'K'
                a,b=(frame['board'].index(symbol) for frame in frames[ply+1:ply+3])
                y=STAY if a==b else b
                fixed=(1.-EPS)*p+EPS/65.
                scores=-np.log(fixed[:,y])
                row=dict(nll=scores.tolist(),step=y!=STAY,color=g['seat'])
                if y!=STAY:
                    cond=fixed[:,:64]/fixed[:,:64].sum(axis=1,keepdims=True)
                    row.update(destination=(-np.log(cond[:,y])).tolist(),
                               top=[int(y in np.argsort(-v,kind='stable')[:4]) for v in cond])
                totals[(g['family'],g['seed'])].append(row)
    families=defaultdict(list)
    for (family,_),rows in totals.items():
        steps=[r for r in rows if r['step']]
        def average(key,selected):
            return np.mean([r[key] for r in selected],axis=0).tolist() if selected else None
        families[family].append(dict(nll=average('nll',rows),destination=average('destination',steps),
                                     top=average('top',steps)))
    rng=random.Random(bootstrap)
    summary={}
    for key in ('nll','destination','top'):
        per_family={}
        for family,gr in families.items():
            values=[r[key] for r in gr if r[key] is not None]
            if values:per_family[family]=np.mean(values,axis=0)
        assert len(per_family)==len(families)
        sign=1 if key=='top' else -1
        diffs=[float(sign*(q[1]-q[0])) for q in per_family.values()]
        boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(5000))
        summary[key]=dict(zip(('uniform','filtered'),np.mean(list(per_family.values()),axis=0).tolist()))
        summary[key].update(gain=mean(diffs),interval=[boot[124],boot[4874]])
    n=sum(len(rows) for rows in totals.values())
    return dict(metrics=summary,families=len(families),seeds=len(totals),replies=n,
                kingSteps=sum(r['step'] for rows in totals.values() for r in rows),unplayed=missed)


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(archive.digest(ROOT/k)==v for k,v in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        weights=fit(p['splits']['train'])
        np.save(OUT/'transitions.npy',weights)
        trans=matrices(weights)
        results={}
        for split in ('validation','test'):
            result=grade(save_predictions(p['splits'][split],trans,split),p['bootstrap'])
            m=result['metrics']
            qualifies=m['nll']['gain']>0 and m['destination']['gain']>0
            if split=='test':
                qualifies &= (result['kingSteps']>=100 and m['destination']['gain']>=.05 and
                              m['destination']['interval'][0]>0 and m['top']['gain']>=0)
            results[split]=result
            if not qualifies:break
        archive.write(OUT/'result.json',dict(**results,qualifies=bool(qualifies and 'test' in results),
                      protocol=archive.digest(PLAN),table=archive.digest(OUT/'transitions.npy')))
        print((OUT/'result.json').read_text(),flush=True)
    except BaseException as exc:
        archive.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        from benchmarks.v7_alias_attack.local_check import compute_slot
        with compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
