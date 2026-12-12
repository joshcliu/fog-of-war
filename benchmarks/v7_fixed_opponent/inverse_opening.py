"""Infer opening positions by asking how likely timed v7 was to play each hidden move."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_target_structure import private_reply_index as archive
from benchmarks.v7_shadow_reply.study import private_inputs
from benchmarks.compute_slot import compute_slot

referee = archive.referee
ROOT = archive.ROOT
ID = 'local-v7-inverse-opening-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
LAWS = ('uniform','ply','private')


def load(path):
    return json.loads(path.read_bytes())


def register():
    base = ROOT/'benchmarks/plans/local-v7-transferred-private-replies-2026-11-27-v1.json'
    source = load(base)
    pins = {str(f.relative_to(ROOT)):archive.digest(f) for f in
            [Path(__file__).resolve(),Path(archive.__file__),base,ROOT/'benchmarks/v7_shadow_reply/study.py',
             ROOT/'vendor/mit-starter/referee.py',ROOT/'dist/fogitos-v7-tactical32.zip']}
    cases = []
    for stage in ('train','test'):
        records = source['train'] if stage=='train' else source['evaluate']
        for row in records:
            original = ROOT/row['source']
            seats = ('both',) if stage=='train' else archive.SIDES
            for seat in seats:
                folder = original.parent if stage=='train' else original.parent.with_name(
                    f"direct-v7-{row['seed']}-candidate-{seat}")
                replay = folder/'replay.json.gz'
                protocol = folder.parent.parent/'protocol.json'
                spec = load(folder/'spec.json')
                receipt = load(folder/'receipt.json')
                assert load(protocol)['release']==source['release']==pins['dist/fogitos-v7-tactical32.zip']
                assert spec['seed']==row['seed'] and spec['opponent']=='v7' and not spec['opening']
                assert receipt['opening']==[] and receipt['clock']==[180,2]
                assert spec['arm']==('v7' if stage=='train' else 'candidate')
                for idx,s in enumerate(archive.SIDES):
                    if seat==s:
                        continue
                    cmd=receipt['commands'][idx]
                    root='/mnt/md0/jcliu/fog-of-war/.build/'+protocol.parent.name+'-players/v7'
                    assert root in cmd or root+'/run.sh' in cmd
                    assert cmd[cmd.index('--seed')+1]==str(spec[s+'Seed'])
                if stage=='train':
                    assert archive.digest(replay)==source['pins'][row['source']]
                for f in (replay,folder/'spec.json',folder/'receipt.json',protocol):
                    pins[str(f.relative_to(ROOT))]=archive.digest(f)
                cases.append(dict(stage=stage,seat=seat,seed=row['seed'],path=str(replay.relative_to(ROOT))))
    train={c['seed'] for c in cases if c['stage']=='train'}
    test={c['seed'] for c in cases if c['stage']=='test'}
    assert len(cases)==200 and len(train)==100 and len(test)==50 and train.isdisjoint(test)
    archive.write(PLAN,dict(id=ID,cases=cases,pins=pins,bootstrap=3691100001,
        design='Use the first two hidden moves from naturally played 180+2 games. Enumerate every legal nonterminal history matching all actor observations and own moves. On identical paths compare uniform legal moves, empirical per-ply target move frequencies, and empirical timed-v7 choices at the hypothesized full defender private input shrunk toward the same per-ply frequencies. Each frequency distribution has four pseudo-observations from its parent. Condition on our own chosen moves as interventions. Use all our legal next actions to predict whether the opponent could immediately capture the moved piece or our king. Seal all distributions before scoring against the real board. Uniform and behavior weights never remove support.',
        population='100 ordinary-v7 training games, 50 independent Linux seeds with both seats of the sighting challenger against frozen v7. Natural starts only. Include every position after two opposing moves. Report unseen/seen initial move pairs as a descriptive split. This is a target-specific, on-archive opening test; late turns, on-policy intervention value and generalization to new opening families require separate measurement.',
        gate='Require at least 40 complete seat pairs and all three laws to contain the actual placement on every enrolled decision. An early terminal leaves that seat ineligible and is counted. Relative to the per-ply law require a placement log-loss gain of at least 0.05 nats and a positive lower 95% seed-paired bootstrap bound. Also require a lower mean Brier score for immediate moved-piece capture across the entire legal menu and no deterioration for immediate king loss. Passing qualifies a private decision intervention, not a new release.'))


def frames(case):
    with gzip.open(ROOT/case['path'],'rt') as stream:
        game=json.load(stream)
    assert game['timeControl']==dict(baseSeconds=180,incrementSeconds=2)
    if case['stage']=='train':
        assert game['white']==game['black']=='v7'
    else:
        assert game[case['seat']]=='candidate' and game['black' if case['seat']=='white' else 'white']=='v7'
    return game['frames']


def fitting(cases):
    per_ply, per_input = defaultdict(Counter), defaultdict(Counter)
    openings=set()
    for c in cases:
        data=frames(c)
        openings.add(tuple(f['move'] for f in data[1:3]))
        keys=[archive.init_key(s,data[0][s]) for s in archive.SIDES]
        for i,f in enumerate(data[1:5]):
            action=f['move']
            per_ply[i][action]+=1
            per_input[keys[i%2]][action]+=1
            for j,s in enumerate(archive.SIDES):
                keys[j]=archive.advance(keys[j],f[s],action if j==i%2 else None)
    return per_ply, per_input, openings


def contact(board, move):
    """Referee geometry at one conditional world, including a vacated blocker."""
    board.push(move)
    try:
        captures=referee.fow_moves(board)
        at=move.to_square
        king=board.king(not board.turn)
        return (any(m.to_square==at or (board.is_en_passant(m) and
                    m.to_square+(-8 if board.turn else 8)==at) for m in captures),
                any(m.to_square==king for m in captures))
    finally:
        board.pop()


def posterior(seat, sights, own, ply_counts, input_counts):
    defender='black' if seat=='white' else 'white'
    color=defender=='white'
    initial=referee.FowBoard()
    assert referee.observation(initial,not color)==sights[0] and len(own)==len(sights)-1
    frontier=[(initial,archive.init_key(defender,referee.observation(initial,color)),(1.,1.,1.))]
    for i,(fixed,view) in enumerate(zip(own,sights[1:],strict=True)):
        after=[]
        for board,key,reach in frontier:
            legal=referee.fow_moves(board)
            hidden=board.turn==color
            assert hidden==(fixed is None)
            if hidden:
                historic=input_counts.get(key,{})
                menu={m.uci() for m in legal}
                assert not (historic.keys()-menu)
                marginal=ply_counts[i]
                denom=sum(marginal[m] for m in menu)+4
            for move in legal:
                name=move.uci()
                if not hidden and name!=fixed:
                    continue
                child=board.copy(stack=False)
                child.push(move)
                # By ply four neither repetition nor the 50-move limit can trigger.
                if referee.observation(child,not color)!=view or referee.outcome(child,Counter()):
                    continue
                next_key=archive.advance(key,referee.observation(child,color),name if hidden else None)
                weights=reach
                if hidden:
                    flat=1/len(legal)
                    common=(marginal[name]+4*flat)/denom
                    personal=(historic.get(name,0)+4*common)/(sum(historic.values())+4)
                    weights=tuple(w*q for w,q in zip(reach,(flat,common,personal),strict=True))
                after.append((child,next_key,weights))
        frontier=after
    states={}
    for b,_,weights in frontier:
        key=b.fen(en_passant='fen',promoted=True)
        if key not in states:
            states[key]=(b,[0.,0.,0.])
        for j,w in enumerate(weights):
            states[key][1][j]+=w
    assert states
    totals=[sum(ws[j] for b,ws in states.values()) for j in range(3)]
    placement=defaultdict(lambda:[0.,0.,0.])
    risks={}
    for board,ws in states.values():
        name=board.board_fen(promoted=True)
        menu={m.uci():m for m in referee.fow_moves(board)}
        if not risks:
            risks={k:[[0.,0.] for law in LAWS] for k in menu}
        assert menu.keys()==risks.keys()
        for j,w in enumerate(ws):
            placement[name][j]+=w/totals[j]
        for k,m in menu.items():
            capture,king=contact(board,m)
            for j,w in enumerate(ws):
                risks[k][j][0]+=capture*w/totals[j]
                risks[k][j][1]+=king*w/totals[j]
    assert all(math.isclose(sum(v[j] for v in placement.values()),1.,abs_tol=1e-9) for j in range(3))
    return dict(histories=len(frontier),placement=placement,risks=risks)


def run():
    p=load(PLAN)
    assert all(archive.digest(ROOT/k)==h for k,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        training=[c for c in p['cases'] if c['stage']=='train']
        evaluation=[c for c in p['cases'] if c['stage']=='test']
        ply_counts,input_counts,openings=fitting(training)
        cache={}
        indices={}
        rows=[]
        for case in evaluation:
            data=frames(case)
            seat=case['seat']
            ply=4 if seat=='white' else 3
            if len(data)<=ply+1:
                rows.append(dict(case=case,early=True))
                continue
            sights,own=private_inputs(data,seat,ply)
            key=(seat,tuple(sights),tuple(own))
            if key not in cache:
                indices[key]=len(cache)
                cache[key]=posterior(seat,sights,own,ply_counts,input_counts)
            rows.append(dict(case=case,ref=indices[key]))
        sealed=OUT/'predictions.json.gz'
        with sealed.open('xb') as f:
            f.write(gzip.compress(json.dumps(dict(inputs=list(cache),values=list(cache.values()),rows=rows)).encode(),mtime=0))
        with gzip.open(sealed,'rt') as f:
            predictions=json.load(f)
        ledger=[]
        for row in predictions['rows']:
            if row.get('early'):
                continue
            c=row['case'];data=frames(c)
            seat=c['seat'];ply=4 if seat=='white' else 3
            guess=predictions['values'][row['ref']]
            board=referee.FowBoard()
            for f in data[1:ply+1]:
                board.push(board.parse_uci(f['move']))
            prob=guess['placement'][board.board_fen(promoted=True)]
            assert min(prob)>0
            actual={m.uci():contact(board,m) for m in referee.fow_moves(board)}
            assert actual.keys()==guess['risks'].keys()
            scores={}
            for j,law in enumerate(LAWS):
                brier=[mean((guess['risks'][k][j][t]-v[t])**2 for k,v in actual.items()) for t in range(2)]
                scores[law]=dict(nll=-math.log(prob[j]),capture=brier[0],king=brier[1])
            ledger.append(dict(seed=c['seed'],seat=seat,seen=tuple(f['move'] for f in data[1:3]) in openings,
                               histories=guess['histories'],scores=scores))
        archive.write(OUT/'ledger.json',ledger)
        metrics={law:{k:mean(r['scores'][law][k] for r in ledger) for k in ('nll','capture','king')} for law in LAWS}
        paired=defaultdict(list)
        for row in ledger:
            paired[row['seed']].append(row['scores']['ply']['nll']-row['scores']['private']['nll'])
        complete=sum(len(v)==2 for v in paired.values())
        gains=[mean(items) for items in paired.values()]
        rng=random.Random(p['bootstrap'])
        boot=sorted(mean(rng.choices(gains,k=len(gains))) for _ in range(5000))
        gain=mean(gains)
        def subset(rows):
            return dict(rows=len(rows),gain=mean(r['scores']['ply']['nll']-r['scores']['private']['nll'] for r in rows) if rows else None)
        result=dict(protocol=archive.digest(PLAN),seal=archive.digest(sealed),decisions=len(ledger),privateInputs=len(cache),
                    completePairs=complete,early=len(evaluation)-len(ledger),
                    metrics=metrics,placementGain=gain,paired95=[boot[124],boot[4874]],
                    bySeat={s:subset([r for r in ledger if r['seat']==s]) for s in archive.SIDES},
                    byOpening={str(seen):subset([r for r in ledger if r['seen']==seen]) for seen in (False,True)},
                    qualifies=complete>=40 and gain>=.05 and boot[124]>0 and metrics['private']['capture']<metrics['ply']['capture']
                    and metrics['private']['king']<=metrics['ply']['king'])
        archive.write(OUT/'result.json',result)
        print(json.dumps(result),flush=True)
    except BaseException as error:
        archive.write(OUT/'failure.json',dict(error=repr(error)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
