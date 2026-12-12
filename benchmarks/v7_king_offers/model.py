"""Estimate v7's response to an adjacent piece from the defending player's sights."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_target_structure import king_capture_offers as census, verified_target_archive as archive
from benchmarks.v7_target_structure import king_forecast as king
from uniform_random import ObservationTracker


ROOT=king.ROOT
ID='local-v7-king-offer-response-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
chess=census.chess
KINDS='pnbrq'
REPLICATION=ROOT/'results/sketch5-v7-overnight-field-2026-11-24-v3'


def verify_archive(path):
    if REPLICATION not in path.parents:
        return archive.verify(path)
    spec=json.loads(path.read_bytes())
    receipt=json.loads(path.with_name('receipt.json').read_bytes())
    assert spec['mode']==spec['opponent']=='v7' and spec['arm']=='ordinary' and path.parent.name==spec['id']
    expected=[archive.expected_command(path,spec,side) for side in ('white','black')]
    for command in expected:
        assert command[9]==archive.REMOTE+'.build/misty-system-allocator-v1/venv/bin/python'
        command[9]=archive.REMOTE+'.venv-attacker-v1/bin/python'
    assert receipt['commands']==expected and receipt['clock']==[180,2] and receipt['opening']==spec['opening']
    return spec


def stimulus(before,after,defender_white):
    own_king='K' if defender_white else 'k'
    origin=after.index(own_king)
    destinations=[]
    for sq in chess.scan_forward(chess.BB_KING_ATTACKS[origin]):
        symbol=after[sq]
        if symbol.lower() in KINDS and symbol.isupper()!=defender_white and before[sq]!=symbol:
            destinations.append(sq)
    if len(destinations)!=1:return None
    dest=destinations[0]
    take=chess.Move(origin,dest)
    # Unseen sliders and rays through fog cannot contribute to this fact.
    defended=bool(census.certain_support(after,take,not defender_white))
    replaced=before[dest].isalpha() and before[dest].isupper()==defender_white
    return take,KINDS.index(after[dest].lower()),defended,replaced


def classification(move,take):
    return 0 if move==take else 1 if move.to_square==take.to_square else 2


def index(mask,kind,visible,replaced):
    return ((mask*5+kind)*2+int(visible))*2+int(replaced)


def private_rows(views,own_moves,side,skip):
    white=side=='white'
    tracker=ObservationTracker(white)
    for ply,after in enumerate(views):
        tracker.observe(after)
        if (ply%2==0)!=white:continue
        seq=ply//2
        if ply and ply>skip:
            cue=stimulus(views[ply-1],after,white)
            if cue:
                take,kind,visible,replaced=cue
                menu=tracker.legal_moves()
                assert take in menu
                classes={classification(m,take) for m in menu}
                mask=sum(1<<c for c in classes)
                yield dict(ply=ply,mask=mask,key=index(mask,kind,visible,replaced),take=take.uci())
        if seq<len(own_moves):tracker.record_move(chess.Move.from_uci(own_moves[seq]))


def examples(rel,original,with_labels):
    path=ROOT/rel
    spec=json.loads(path.read_bytes())
    if original:spec,frames=king.load_game(rel)
    else:
        verify_archive(path)
        with gzip.open(path.with_name('replay.json.gz'),'rt') as handle:game=json.load(handle)
        assert game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        assert all(game[s]==('ordinary' if s==spec['color'] else 'v7') for s in ('white','black'))
        frames=game['frames']
    assert spec['opening']==[f['move'] for f in frames[1:len(spec['opening'])+1]]
    for idx,side in enumerate(('white','black')):
        own=[f['move'] for f in frames[1+idx::2]]
        views=[f[side] for f in frames]
        for item in private_rows(views,own,side,len(spec['opening'])):
            ply=item['ply']
            if ply+1>=len(frames):continue
            record=item | dict(side=side,game=spec['id'],seed=spec['seed'],
                               family=' '.join(spec['opening'][:2]),source=rel)
            if with_labels:
                label=classification(chess.Move.from_uci(frames[ply+1]['move']),chess.Move.from_uci(item['take']))
                assert item['mask'] & (1<<label)
                record['label']=label
            yield record


def tables(train):
    pooled=defaultdict(Counter)
    detail=defaultdict(Counter)
    for r in train:
        pooled[r['mask']][r['label']]+=1
        detail[r['key']][r['label']]+=1
    simple=[];rich=[]
    for k in range(8*5*2*2):
        mask=k//20
        prior=[pooled[mask][c]+.5 if mask & (1<<c) else 0. for c in range(3)]
        prior=[v/sum(prior) for v in prior] if mask else [0.]*3
        obs=detail[k]
        simple.append(prior)
        rich.append([(obs[c]+12*prior[c])/(obs.total()+12) for c in range(3)])
    return simple,rich


def register():
    old=json.loads(king.PLAN.read_bytes())
    train=old['splits']['train']
    exclude={tuple(json.loads((ROOT/z).read_bytes())['opening'][:2]) for z in train}
    eligible,pins=archive.sources()
    protocol=REPLICATION/'protocol.json'
    meta=json.loads(protocol.read_bytes())
    assert meta['release']==king.archive.digest(ROOT/'dist/fogitos-v7-tactical32.zip') and meta['frozenExperiment']==archive.FROZEN
    pins[str(protocol.relative_to(ROOT))]=king.archive.digest(protocol)
    for source in sorted(REPLICATION.glob('replicate/v7-*-v7-*/spec.json')):
        if not source.with_name('replay.json.gz').exists():continue
        spec=verify_archive(source)
        if spec['seed'] in (4261400002,4261400049):continue
        eligible[tuple(spec['opening'][:2])].append(str(source.relative_to(ROOT)))
    fam=sorted(set(eligible)-exclude,key=lambda f:king.hashlib.sha256(('king-offers/'+str(f)).encode()).digest())
    assert len(fam)>=30
    splits={'validation':[z for f in fam[:10] for z in eligible[f]],
            'test':[z for f in fam[10:] for z in eligible[f]]}
    archive.pin_inputs(pins,[z for paths in splits.values() for z in paths])
    for f in (Path(__file__).resolve(),Path(archive.__file__).resolve(),Path(census.__file__).resolve(),
              king.PLAN,census.OUT,ROOT/'vendor/mit-starter/uniform_random.py'):
        pins[str(f.relative_to(ROOT))]=king.archive.digest(f)
    king.archive.write(PLAN,dict(id=ID,pins=old['pins']|pins,splits=splits,train=train,bootstrap=3571104001,
        law='Time 180+2. Input is the defender’s two private observations, complete legal menu and its previous moves. A single new visible enemy pawn through queen next to its king creates an offer. Categories are king capture of this piece, other capture of this piece, or any other action. Pool half-count-smoothed frequencies by legal category mask. Compare with rates by offered piece, whether a defender-owned piece was replaced, and whether visible enemy geometry certifies that taking with the king loses immediately (fogged squares block rays). Use 12 pseudo-observations from the pooled conditional model in every cell. No true-board danger, actual king safety, future observations, seed or opponent log is a feature.',
        assessment='Train on the 300 one-per-seed development games. Validation and assessment grouped by first two scripted plies, all disjoint from training. Freeze the table and seal all predicted probabilities for each split before joining replies to it for grading. No retuning. Report multiclass log loss, accuracy, and king-capture Brier score; average by seed then family. Validation must improve log loss. Test needs at least 80 actual decisions in at least eight represented families, at least 12 king captures, positive paired 95% lower bound for log-loss gain, mean gain at least .02 nats, and no deterioration in king-capture Brier score. Count empty families separately. Testing stops on any integrity error. A pass earns native deployment qualification and terminal games. Class prediction from the real defending view is an intermediate diagnostic. The challenger must simulate that view from its own search roots.'))


def grade(rows,bootstrap):
    groups=defaultdict(lambda:defaultdict(list))
    for row in rows:
        groups[row['family']][row['seed']].append(row)
    values=defaultdict(list)
    for family,seeds in groups.items():
        by_seed=defaultdict(list)
        for items in seeds.values():
            scores=defaultdict(list)
            for r in items:
                y=r['label']
                for name,p in zip(('pooled','private'),r['forecasts'],strict=True):
                    assert math.isclose(sum(p),1.) and p[y]>0
                    scores[name,'nll'].append(-math.log(p[y]))
                    scores[name,'kingBrier'].append((p[0]-int(y==0))**2)
                    scores[name,'top'].append(int(max(range(3),key=p.__getitem__)==y))
            for k,x in scores.items():by_seed[k].append(mean(x))
        for k,x in by_seed.items():values[k].append(mean(x))
    diffs=[x-y for x,y in zip(values['pooled','nll'],values['private','nll'],strict=True)]
    if not diffs:return dict(decisions=0,families=0,kingTook=0,gain=0,paired95=[0,0],metrics={})
    rng=random.Random(bootstrap)
    boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(5000))
    return dict(decisions=len(rows),kingTook=sum(r['label']==0 for r in rows),families=len(groups),
                gain=mean(diffs),paired95=[boot[124],boot[4874]],
                metrics={k:{a:mean(values[a,k]) for a in ('pooled','private')} for k in ('nll','top','kingBrier')})


def run():
    plan=json.loads(PLAN.read_bytes())
    assert all(king.archive.digest(ROOT/f)==h for f,h in plan['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        train=[r for z in plan['train'] for r in examples(z,True,True)]
        simple,rich=tables(train)
        king.archive.write(OUT/'table.json',dict(pooled=simple,private=rich,examples=len(train)))
        summary={}
        for split,paths_ in plan['splits'].items():
            predictions=[]
            for z in paths_:
                for r in examples(z,False,False):
                    predictions.append(r | {'forecasts':[simple[r['key']],rich[r['key']]]})
            king.archive.write(OUT/(split+'-forecasts.json'),predictions)
            sealed=json.loads((OUT/(split+'-forecasts.json')).read_bytes())
            rows=[r for z in paths_ for r in examples(z,False,True)]
            for r,s in zip(rows,sealed,strict=True):
                assert 'label' not in s and (r['source'],r['side'],r['ply'])==(s['source'],s['side'],s['ply'])
                r['forecasts']=s['forecasts']
            report=grade(rows,plan['bootstrap'])
            report['emptyFamilies']=len({tuple(json.loads((ROOT/z).read_bytes())['opening'][:2]) for z in paths_})-report['families']
            summary[split]=report
            if report['gain']<=0:break
        test=summary.get('test',{})
        ok=(test.get('decisions',0)>=80 and test['families']>=8 and test['kingTook']>=12
            and test['gain']>=.02 and test['paired95'][0]>0
            and test['metrics']['kingBrier']['private']<=test['metrics']['kingBrier']['pooled'])
        king.archive.write(OUT/'result.json',dict(splits=summary,qualifies=ok,table=king.archive.digest(OUT/'table.json')))
    except BaseException as exc:
        king.archive.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        from benchmarks.compute_slot import compute_slot
        with compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
