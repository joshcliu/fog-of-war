"""Estimate how often the frozen defender misses a check on a hypothetical board."""
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_king_probe.study import ROOT, archive, chess, read, referee
from benchmarks.v7_target_structure import verified_target_archive as trusted

ID = 'local-v7-check-defenses-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
TRAIN = ROOT/'benchmarks/plans/local-v7-mixed-commit-2026-11-27-v1.json'
TEST = ROOT/'results/sketch5-v8-color-width-600-2026-11-25-v1'
MODELS = ('geometry','visibility','memory')


def register():
    parent = read(TRAIN)
    training = [str(Path(block['paths'][0])/'spec.json') for block in parent['assignments']]
    families = {tuple(read(ROOT/spec)['opening'][:2]) for spec in training}
    release = archive.digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    assert read(TEST/'protocol.json')['release']==release
    pins = {str(p.relative_to(ROOT)):archive.digest(p) for p in
            (TRAIN,Path(__file__).resolve(),Path(trusted.__file__).resolve(),TEST/'protocol.json')}
    def add(p):
        pins[str(p.relative_to(ROOT))]=archive.digest(p)
    for rel in training:
        spec=ROOT/rel
        for p in (spec,spec.with_name('receipt.json'),spec.with_name('replay.json.gz')):
            assert parent['pins'][str(p.relative_to(ROOT))]==archive.digest(p)
            add(p)
    # Choose one execution for a prefix and attacking seat, before reading its result.
    groups=defaultdict(list)
    for spec in sorted((TEST/'match').glob('*/spec.json')):
        if not spec.with_name('replay.json.gz').is_file():
            continue
        s=read(spec)
        assert s['arm']=='challenger' and s['opponent']=='v7'
        opening=tuple(s['opening'])
        if opening[:2] in families:
            continue
        defender='black' if s['color']=='white' else 'white'
        receipt=read(spec.with_name('receipt.json'))
        assert receipt['clock']==[180,2] and receipt['opening']==list(opening)
        assert receipt['commands'][int(defender=='black')]==trusted.expected_command(spec,s,defender)
        groups[opening,s['color']].append(spec)
    assessment=[]
    for key,options in sorted(groups.items()):
        chosen=min(options,key=lambda p:hashlib.sha256(('defense-panel/'+str(p.relative_to(ROOT))).encode()).digest())
        for p in (chosen,chosen.with_name('receipt.json'),chosen.with_name('replay.json.gz')):
            add(p)
        assessment.append(str(chosen.relative_to(ROOT)))
    assert len(training)==300 and len(assessment)>=100
    archive.write(PLAN,dict(id=ID,pins=pins,training=training,assessment=assessment,bootstrap=3592000001,
        design='Use the frozen v7 defender on every free move after which its king is attacked and it has both a legal surviving and losing reply. Fit event frequency tables on 300 timed v7 self-play games. Evaluate only the verified v7 seat against wider-search challengers on distinct first-move pairs. Freeze the tables and predicted risks before joining assessment labels.',
        geometry='Classify each situation by fraction of all legal replies that save the king (quartiles) and availability of a safe capture of a checking piece. Estimate the rate of v7 losing its king immediately, with 12 prior cases per bucket drawn from the global training rate with Jeffreys smoothing.',
        cues='Within each geometry bucket compare adding only whether the defender currently sees a checker, or instead three categories: visible now, currently hidden but the defender saw at least one checking piece at its source immediately before the checking move, or hidden on both frames. Shrink each category by 12 cases to its geometry bucket. For castling track the rook displacement as well. The prediction is for a hypothetical world, not a legal playing input with access to the referee. Online use would require integrating over private-history-consistent worlds.',
        gate='Primary difference is geometry log loss minus memory log loss on unforced checks. Average by first-move pair. Require >=100 graded events in >=20 held-out opening families, >=0.02 nats gain and positive family-bootstrap 95% lower bound. Report visibility-only, descriptive raw rates, common-support comparisons and the corresponding geometrically forced and universally safe events. Failed gate closes this estimator without games.'))


def features(board,move,pre_view,post_view):
    defender=board.turn
    king=board.king(defender)
    checkers=set(board.attackers(not defender,king))
    if not checkers:
        return None
    visible=any(post_view[s]!='?' for s in checkers)
    tracked=False
    for s in checkers:
        origin=s
        if s==move.to_square:
            origin=move.from_square
        elif board.piece_type_at(move.to_square)==chess.KING and abs(move.from_square-move.to_square)==2:
            if s==(move.from_square+move.to_square)//2:
                origin=move.from_square+(3 if move.to_square>move.from_square else -4)
        tracked |= pre_view[origin].isalpha()
    legal=referee.fow_moves(board)
    safe=0
    takes_checker=False
    for reply in legal:
        takes=reply.to_square in checkers or (board.is_en_passant(reply)
              and reply.to_square+(-8 if defender else 8) in checkers)
        board.push(reply)
        survives=not board.is_attacked_by(not defender,board.king(defender))
        board.pop()
        safe += survives
        takes_checker |= takes and survives
    assert legal
    return dict(safe=safe,legal=len(legal),captures=takes_checker,
                cue='visible' if visible else ('tracked' if tracked else 'unseen'))


def events(paths,training):
    for rel in paths:
        spec=ROOT/rel
        s=read(spec)
        game=read(spec.with_name('replay.json.gz'))
        assert game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        b=referee.FowBoard()
        frames=game['frames']
        for ply,next_frame in enumerate(frames[1:],1):
            move=b.parse_uci(next_frame['move'])
            seat='black' if b.turn else 'white'
            b.push(move)
            if ply<=len(s['opening']) or ply+1>=len(frames) or (not training and seat==s['color']):
                continue
            x=features(b,move,frames[ply-1][seat],next_frame[seat])
            if x is not None:
                yield dict(**x,spec=rel,ply=ply,seat=seat,family=' '.join(s['opening'][:2]))


def labels(paths):
    lookup={}
    for rel in paths:
        g=read((ROOT/rel).with_name('replay.json.gz'))
        end=len(g['frames'])-1
        lookup[rel]=(end,g['reason'],g['result'])
    return lookup


def target(x,ends):
    end,reason,result=ends[x['spec']]
    missed=end==x['ply']+1 and reason=='King capturable'
    if missed:
        assert result==('1-0' if x['seat']=='black' else '0-1')
    return int(missed)


def bucket(x):
    return f"{min(3,4*x['safe']//x['legal'])}:{int(x['captures'])}"


def fit(rows,ends):
    counts=defaultdict(Counter)
    for x in rows:
        if not 0<x['safe']<x['legal']:
            continue
        g=bucket(x)
        for k in ('all',g,g+'/visible/'+str(x['cue']=='visible'),g+'/cue/'+x['cue']):
            counts[k].update(n=1,miss=target(x,ends))
    return dict(counts)


def risks(x,counts):
    def shrunk(k,p):
        c=counts.get(k,{})
        return (c.get('miss',0)+12*p)/(c.get('n',0)+12)
    g=bucket(x)
    parent=(counts['all']['miss']+.5)/(counts['all']['n']+1)
    p=shrunk(g,parent)
    return dict(geometry=p,visibility=shrunk(g+'/visible/'+str(x['cue']=='visible'),p),
                memory=shrunk(g+'/cue/'+x['cue'],p))


def grade(rows,ends,seed):
    groups=defaultdict(list)
    rates=defaultdict(Counter)
    for x in rows:
        y=target(x,ends)
        kind=('forced' if x['safe']==0 else 'allSafe' if x['safe']==x['legal'] else 'avoidable')
        if kind!='avoidable':
            assert y==int(kind=='forced')
        rates[kind+'/'+x['cue']].update(checks=1,immediateWins=y)
        if kind=='avoidable':
            groups[x['family']].append({k:-math.log(p if y else 1-p) for k,p in x['risks'].items()})
    avgs={k:[mean(r[k] for r in group) for group in groups.values()] for k in MODELS}
    gains=[a-b for a,b in zip(avgs['geometry'],avgs['memory'],strict=True)]
    rng=random.Random(seed)
    boot=sorted(mean(rng.choices(gains,k=len(gains))) for _ in range(10000))
    comparisons=defaultdict(lambda:defaultdict(Counter))
    for x in rows:
        if 0<x['safe']<x['legal']:
            group='visible' if x['cue']=='visible' else 'hidden'
            comparisons[bucket(x)][group].update(n=1,miss=target(x,ends))
    matched={k:v for k,v in comparisons.items() if len(v)==2}
    size=sum(min(v[s]['n'] for s in v) for v in matched.values())
    def standardized(s):
        return sum(min(v[q]['n'] for q in v)*v[s]['miss']/v[s]['n'] for v in matched.values())/size if size else None
    n=sum(map(len,groups.values()))
    return dict(cases=n,families=len(groups),rates=rates,meanLogLoss={k:mean(v) for k,v in avgs.items()},
                commonGeometry=dict(strata=len(matched),effectivePerGroup=size,
                                    hidden=standardized('hidden'),visible=standardized('visible')),
                gain=mean(gains),paired95=[boot[249],boot[9749]],
                qualifies=n>=100 and len(groups)>=20 and mean(gains)>=.02 and boot[249]>0)


def run():
    cfg=read(PLAN)
    assert all(archive.digest(ROOT/k)==v for k,v in cfg['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        table=fit(events(cfg['training'],True),labels(cfg['training']))
        archive.write(OUT/'table.json',table)
        forecasts=[x|dict(risks=risks(x,table)) for x in events(cfg['assessment'],False)]
        archive.write(OUT/'forecasts.json',forecasts)
        result=grade(read(OUT/'forecasts.json'),labels(cfg['assessment']),cfg['bootstrap'])
        archive.write(OUT/'result.json',dict(**result,assessmentGames=len(cfg['assessment']),
                      plan=archive.digest(PLAN),forecasts=archive.digest(OUT/'forecasts.json')))
        print(result,flush=True)
    except BaseException as exc:
        archive.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit('use register or no arguments')
