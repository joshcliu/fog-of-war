"""Time-spending ablations and a disjoint matched field confirmation for Fogitos v7."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v7_overnight_field.build import build

field=grid.field
SIDES=field.SIDES
NEW={'ordinary-extra','verify','prepare'}

def roster(p,stage,modes):
    panel=p['studies'][stage]
    protocol=dict(p,openings=panel['openings'],firstSeed=panel['firstSeed'],opponents=panel['opponents'])
    return [dict(s, mode=mode, stage=stage, id=s['id'].replace('challenger',mode),
                 arm='ordinary' if mode=='v7' else 'challenger')
            for s in field.fixture(protocol,'match') if s['arm']=='challenger' for mode in modes]

def command(p,s,side,out,dest):
    if side!=s['color'] or s['mode']=='v7':
        return grid.original_command(p,s,side,out,dest)
    mode=s['mode']
    brain=out/'brain' if mode in NEW else ROOT/p['sourceStudy']/'brain'
    args=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],brain)
    args.insert(1,'FOGITOS_EXACT_BELIEF=1')
    if mode in NEW:
        args.insert(1,'FOGITOS_NIGHT='+mode)
    elif mode=='score':
        args.insert(1,'FOGITOS_PRICE_SIGHTING=1')
    else:
        assert mode=='filter'
    return [*args,'--laboratory']

def game(p,dest):
    grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    row=field.read(dest/'audited.json')
    usage=Counter()
    for side in SIDES:
        file=dest/(side+'.jsonl.gz')
        if not file.exists():
            assert row['forfeit'] or (row['opponent']=='greedy' and side!=row['color'])
            continue
        focus=side==row['color']
        mode=row['mode']
        with gzip.open(file,'rt') as f:
            for t in map(json.loads,f):
                if 'beliefSeconds' in t and focus and mode!='v7':
                    assert t.get('combinedBelief') and 'revealRejectedTotal' in t
                if t.get('decisionSource')!='search':
                    continue
                assert ('nightMode' in t)==(focus and mode in NEW)
                assert ('sightCalls' in t)==(focus and mode=='score')
                if not focus:
                    continue
                usage['searches']+=1
                if mode in NEW:
                    assert t['nightMode']==mode
                    if mode!='verify':
                        assert not t['verificationChanged']
                    if t['verificationChanged']:
                        assert t['verifyComplete'] and t['move']==t['challengedMove']
                        assert min(t['verifyMarginA'],t['verifyMarginB'])>.08
                    if mode=='prepare' and not t.get('forced',False) and 'nativeMove' in t and t.get('nightEligible'):
                        assert t['move']==t['nativeMove']
                for k in ('nightEligible','verificationBoards','verifyComplete','verificationChanged',
                          'preparedRootsReused','conditionalRows','conditionalEdges','sightDirected',
                          'afterSearchSeconds','nightInterrupted','iterations','searchSeconds'):
                    usage[k]+=t.get(k,0)
    row['usage']=dict(usage)
    field.save(dest/'audited.json',row)

def panel_summary(rows,modes,rivals,base,seed):
    cells={(r['opponent'],r['mode'],r['seed'],r['color']):r['points'] for r in rows}
    seeds=sorted({r['seed'] for r in rows})
    assert len(cells)==len(rows)==len(seeds)*len(rivals)*2*len(modes)
    rng=random.Random(seed)
    draws=[rng.choices(range(len(seeds)),k=len(seeds)) for _ in range(4000)]
    def interval(vals):
        z=sorted(sum(vals[i] for i in d)/len(vals) for d in draws)
        return [z[99],z[3899]]
    result={}
    for mode in modes:
        per={}
        vals_by_rival=[]
        for rival in rivals:
            diffs=[]
            for s in seeds:
                diffs.append(sum(cells[rival,mode,s,c]-cells[rival,base,s,c] for c in SIDES)/2)
            vals_by_rival.append(diffs)
            group=[r for r in rows if r['opponent']==rival and r['mode']==mode]
            per[rival]=dict(games=len(group),points=sum(r['points'] for r in group),delta=mean(diffs),paired95=interval(diffs),
                            byColor={c:sum(r['points'] for r in group if r['color']==c) for c in SIDES})
        vals=[mean(v) for v in zip(*vals_by_rival)]
        group=[r for r in rows if r['mode']==mode]
        usage=Counter()
        for r in group:usage.update(r['usage'])
        result[mode]=dict(byOpponent=per,delta=mean(vals),paired95=interval(vals),usage=dict(usage),
                          candidateForfeits=sum(r['forfeit']==r['color'] for r in group),
                          forfeits=[r['id'] for r in group if r['forfeit']])
    return result

def run(p,path):
    out=ROOT/p['output']
    for name,h in (p['hashes']|p['remoteHashes']).items():
        assert grid.engine.digest(ROOT/name)==h,name
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',p)
    receipt=build(p,out)
    with patch.object(field,'build',lambda *_:None):
        adapters=field.install(p,out)
    for k in ('mistyPrefixAdapter','rulesPrefixAdapter'):
        assert adapters[k]==p['adapterHashes'][k],k
    receipt.update({k:adapters[k] for k in p['adapterHashes']})
    field.save(out/'build.json',receipt)
    alloc=field.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    lanes=field.bank.shared.bounded.LANES=alloc['lanes']
    field.save(out/'allocation.json',alloc)
    def check_lane(i):
        dest=out/'isolation'/str(i)
        dest.mkdir(parents=True)
        r=field.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--lane',dest],dest/'worker',i,timeout=120)
        assert r['returncode']==0,i
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(check_lane,range(len(lanes))))
    (out/'slots').mkdir()
    (out/'slots'/'0').touch()
    for side in SIDES:
        dest=out/'parity'/side
        dest.mkdir(parents=True)
        field.save(dest/'result.json',field.jobs.probe(p,dest,dict(stage='parity',white=side=='white',seed=p['probeSeed'])))
    workers=len(lanes)
    summaries={}
    locked=None
    for stage,panel in p['studies'].items():
        modes=panel['modes'] if stage!='confirm' else ['v7',locked]
        specs=roster(p,stage,modes)
        expected={s['id']:s for s in specs}
        assert len(expected)==len(specs)
        random.Random(panel['firstSeed']).shuffle(specs)
        field.save(out/(stage+'-roster.json'),specs)
        print(stage,len(specs),'games on',workers,'lanes',flush=True)
        rows=[]
        def worker(spec,lane):
            dest=out/stage/spec['id']
            dest.mkdir(parents=True,exist_ok=False)
            field.save(dest/'spec.json',spec)
            rc=field.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,dest],dest/'worker',lane,timeout=3600)
            if rc['returncode']:
                raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1200:])
            return dict(ok=True,row=field.read(dest/'audited.json'))
        def publish(r):
            with (out/(stage+'-closed.jsonl')).open('a') as f:
                print(json.dumps(r),file=f)
            if r['ok']:
                row=r['row']
                assert all(row[k]==v for k,v in expected[row['id']].items())
                rows.append(row)
                if len(rows)%32==0:
                    print(stage,len(rows),'/',len(specs),flush=True)
        for i in range(0,len(specs),192):
            chunk=specs[i:i+192]
            batch=field.bank.shared.schedule(chunk,lanes[:workers],worker,publish)
            errors=[x for x in batch if not x['ok']]
            if errors or len(batch)!=len(chunk):
                field.save(out/'result.json',dict(status='held for worker audit',stage=stage,completed=len(rows),errors=errors))
                raise RuntimeError('Worker evidence retained')
            failed=[x['row'] for x in batch if x['row']['forfeit'] and (x['row']['plies']==0 or 'startup' in x['row']['reason'].lower())]
            if len(failed)>=2:
                if workers<=8:
                    raise RuntimeError('Repeated startup failures at reduced concurrency')
                workers=max(8,workers//2)
                print('Reduced concurrency after',len(failed),'startup failures to',workers,flush=True)
        assert grid.engine.digest(out/'brain')==receipt['brain']
        summaries[stage]=panel_summary(rows,modes,panel['opponents'],panel['baseline'],p['bootstrapSeed'])
        field.save(out/(stage+'-summary.json'),summaries[stage])
        del rows
        if stage=='screen':
            # Compare field deltas relative to ordinary v7; screen deltas are relative
            # to the filter, so use raw v7/v6 scores versus the same two opponents.
            ranking={}
            for mode in ('filter','score','verify','prepare','ordinary-extra'):
                result=summaries['replicate' if mode in ('filter','score') else 'screen'][mode]
                u=result['usage']
                if mode=='verify' and not u['verificationChanged']:continue
                if mode=='prepare' and not u['preparedRootsReused']:continue
                if mode=='score' and not u['sightDirected']:continue
                if mode=='ordinary-extra' and not u['nightEligible']:continue
                if result['candidateForfeits']>.01*sum(x['games'] for x in result['byOpponent'].values()):continue
                # Adjust for opening difficulty using the same control on each panel.
                anchor=summaries['replicate']['filter']['byOpponent']
                ranking[mode]=mean(result['byOpponent'][r]['delta']+(anchor[r]['delta'] if mode in NEW else 0.) for r in ('v7','v6'))
            if not ranking:
                field.save(out/'result.json',dict(status='no eligible arm',stages=summaries))
                return
            locked=max(ranking,key=ranking.get)
            field.save(out/'locked.json',dict(mode=locked,estimatedGains=ranking,brain=receipt['brain'] if locked in NEW else p['parentBrain']))
        print('Completed',stage,flush=True)
    result=summaries['confirm'][locked]
    qualifies=result['paired95'][0]>0 and result['delta']>=.05 and not result['forfeits'] and not summaries['confirm']['v7']['forfeits'] and all(
        x['delta']>=0 for x in result['byOpponent'].values()) and result['byOpponent']['v7']['points']>result['byOpponent']['v7']['games']/2
    field.save(out/'result.json',dict(status='complete',locked=locked,qualifies=qualifies,stages=summaries))

if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan['id']):run(plan,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            game(plan,Path(sys.argv[2]))
