"""Measure whether two different, naturally played setups draw the same v7 reply."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import sys

from benchmarks.v7_target_structure import concealed_material as material, twin_histories as twins
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, write


ID = 'local-v7-visible-setup-replies-2026-11-27-v1'
PLAN = ROOT / 'benchmarks/plans' / (ID + '.json')
OUT = ROOT / 'results' / ID


def read(path):
    return json.loads(path.read_bytes())


def register():
    archive = read(twins.OUTPUT)
    inputs = (Path(__file__).resolve(), Path(material.__file__), Path(referee.__file__),
              Path(twins.__file__), twins.OUTPUT, ROOT / 'dist/fogitos-v7-tactical32.zip')
    write(PLAN, dict(id=ID, inputs={str(p.relative_to(ROOT)):digest(p) for p in inputs},
        train=list(twins.NAMES[:2]), assessment=twins.NAMES[2], bootstrapSeed=371590001,
        release=archive['release'], blocks=len(archive['blocks']),
        question='At the first naturally differing setup in matched timed v7 games, does seeing the changed board alter the reply? Can either setup punish a defense the target actually repeats?',
        method='Read all 300 same-seed game pairs once. Use the first different post-opening move only. Both runs start this move on the same true board with the same preceding private histories and own moves. Include every pair, including pairs without two replies. Count common and changed defender observations separately, and report legal-menu agreement. On the final independent archive predict each of its two actual replies with its twin and compare to a simple modal reply from the other two archives, conditioned on opening type, defending color, turn and legality. Also count illegal twin predictions as errors. Resample seed pairs for the prediction difference; natural-start estimates are conditional on the same standard opening. At positions with different observations and exactly repeated replies, grade whether one setup yields an immediate king win or a net three material points more than the other via a clean piece capture, allowing the strongest immediate material counter. Check whether that setup had a legal defense which survives the king threat and holds the material gain below three. Preserve colors, terminal results, all misses and the two actual replies. Full states are postgame grades. Neither archive supplied a learned model.',
        gate='The assessment must include at least 12 different-view pairs, a strictly positive seed-paired lower 95% bound for twin prediction over the independent frequency control, and at least three separate seeds where the repeated move actually allowed an avoidable tactical loss on only one branch. Passing justifies testing a private candidate generator against fresh v7 replies. This archive cannot estimate prospective strength.'))


def observe(block, pins):
    source = block['source']
    seed = block['seed']
    games = []
    specs = []
    for side in twins.SIDES:
        folder = ROOT / 'results' / source / 'direct' / f'direct-v7-{seed}-v7-{side}'
        for name in ('spec.json','replay.json.gz'):
            path = folder / name
            if digest(path) != pins[str(path.relative_to(ROOT))]:
                raise ValueError(f'archive digest mismatch: {path}')
        specs.append(read(folder/'spec.json'))
        with gzip.open(folder/'replay.json.gz','rt') as f:
            games.append(json.load(f))
    a,b = (g['frames'] for g in games)
    assert all(specs[0][k]==specs[1][k] for k in ('whiteSeed','blackSeed','opening'))
    assert all(g['white']==g['black']=='v7' and g['timeControl']==dict(baseSeconds=180,incrementSeconds=2) for g in games)
    ply=next((i for i in range(1,min(len(a),len(b))) if a[i]['move']!=b[i]['move']),None)
    assert ply==block['firstDivergence']
    row=dict(source=source,seed=seed,ply=ply,opening=specs[0]['opening'],outcomes=[g['result'] for g in games])
    if ply is None or ply+1>=min(len(a),len(b)):
        return row | dict(excluded='no two observed replies')
    assert ply>len(row['opening'])
    defender=twins.SIDES[ply%2]
    parent=referee.FowBoard()
    prior=Counter([referee.position_key(parent)])
    for i in range(ply):
        assert all(a[i][k]==b[i][k] for k in ('move','white','black','board'))
        if i:
            material.push(parent,parent.parse_uci(a[i]['move']),prior)
    branches=[]
    for frames in (a,b):
        move=frames[ply]['move']
        reply=frames[ply+1]['move']
        key=material.push(parent,parent.parse_uci(move),prior)
        view=referee.observation(parent,parent.turn)
        assert referee.outcome(parent,prior) is None and frames[ply][defender]==view
        menu=sorted(m.uci() for m in referee.fow_moves(parent))
        assert reply in menu
        material.pop(parent,key,prior)
        branches.append(dict(move=move,reply=reply,view=view,menu=menu))
    x,y=branches
    row.update(defender=defender,turn=ply//2+1,branches=branches,
               changedSquares=sum(c!=d for c,d in zip(x['view'],y['view'],strict=True)),
               identicalMenu=x['menu']==y['menu'],sameReply=x['reply']==y['reply'])
    if row['sameReply'] and row['changedSquares']:
        side=parent.turn
        def value(branch, response):
            menu={referee.chess.Move.from_uci(m) for m in branch['menu']}
            grade=material.tactical_value(parent,prior,branch['move'],referee.chess.Move.from_uci(response),branch['view'],menu)
            if grade['terminal'] is None:
                return grade['score']
            outcome,reason=grade['terminal']
            return 100 if outcome==('1-0' if side else '0-1') and reason=='King capturable' else 0
        scores=[value(branch,branch['reply']) for branch in branches]
        row['tacticalGrades']=scores
        high=scores.index(max(scores))
        if min(scores)<3 and max(scores)-min(scores)>=3:
            branch=branches[high]
            row['cheaperDefense']=next((m for m in branch['menu'] if value(branch,m)<3),None)
    return row


def summarize(rows):
    tables={}
    for name,subset in [('changedSight',[r for r in rows if r['changedSquares']]),
                        ('sameSight',[r for r in rows if not r['changedSquares']])]:
        tables[name]=dict(pairs=len(subset),repeated=sum(r['sameReply'] for r in subset),
                          identicalMenus=sum(r['identicalMenu'] for r in subset),
                          avoidableTactics=sum(bool(r.get('cheaperDefense')) for r in subset))
    return tables


def run(plan):
    assert all(digest(ROOT/k)==v for k,v in plan['inputs'].items())
    old=read(twins.OUTPUT)
    assert old['release']==plan['release'] and len(old['blocks'])==plan['blocks']
    OUT.mkdir(exist_ok=False)
    all_rows=[observe(block,old['pins']) for block in old['blocks']]
    write(OUT/'pairs.json',all_rows)
    rows=[r for r in all_rows if 'excluded' not in r]
    train=[r for r in rows if r['source'] in plan['train']]
    test=[r for r in rows if r['source']==plan['assessment']]
    assert len(rows)==len(train)+len(test)
    frequencies=defaultdict(Counter)
    def keys(r):
        return ((r['defender'],bool(r['opening']),r['turn']),(r['defender'],bool(r['opening'])),(r['defender'],))
    for row in train:
        for k in keys(row):
            frequencies[k].update(b['reply'] for b in row['branches'])
    predictions=[]
    for row in test:
        if not row['changedSquares']:
            continue
        right=0
        for branch in row['branches']:
            for k in keys(row):
                observed=[m for m in branch['menu'] if frequencies[k][m]]
                if observed:
                    break
            # The lexical fallback only applies if no prior legal reply was seen in training.
            prediction=min(observed or branch['menu'],key=lambda m:(-frequencies[k][m],m))
            right+=prediction==branch['reply']
        predictions.append(dict(seed=row['seed'],frequencyCorrect=right,twinCorrect=2*int(row['sameReply'])))
    effects=[(r['twinCorrect']-r['frequencyCorrect'])/2 for r in predictions]
    interval=None
    if effects:
        rng=random.Random(plan['bootstrapSeed'])
        boot=sorted(sum(rng.choices(effects,k=len(effects)))/len(effects) for _ in range(10000))
        interval=[boot[249],boot[9749]]
    test_summary=summarize(test)
    qualified=len(effects)>=12 and interval[0]>0 and test_summary['changedSight']['avoidableTactics']>=3
    write(OUT/'result.json',dict(protocol=digest(PLAN),pairs=len(all_rows),excluded=len(all_rows)-len(rows),
          development=summarize(train),assessment=test_summary,byDefender={s:summarize([r for r in test if r['defender']==s]) for s in twins.SIDES},
          allFirstDivergences=summarize(rows),predictions=predictions,frequencyCorrect=sum(r['frequencyCorrect'] for r in predictions),
          twinCorrect=sum(r['twinCorrect'] for r in predictions),assessedReplies=2*len(effects),seedPaired95=interval,qualifies=qualified))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(read(PLAN))
    else:
        raise SystemExit('use register or no arguments')
