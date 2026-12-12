"""Independent scoring pass on sealed hidden-reply predictions."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_hidden_style.study import COLORS, OUT, PLAN, load_game, predict
from benchmarks.rc1_hidden_style.model import Head, Observer, PIECES
from benchmarks.submission_composition.study import read, save, sha

METHODS=('pooled','fixed','adaptive','oracle')


def interval(a):
    rng=np.random.default_rng(1798976101)
    sampled=a[rng.integers(len(a),size=(4000,len(a)))].mean(axis=1)
    return [float(x) for x in np.quantile(sampled,[.025,.975])]


def reload_head(rows):
    table=np.array(rows[0]['count'])
    head=Head(table.shape[1],len(table))
    for row in rows:
        head.counts[tuple(row['key'])]=np.asarray(row['count'])
    return head


def grouping(games, key):
    groups=defaultdict(list)
    for row in games:
        groups[row[key]].append(row['means'])
    # All games have the same primary three methods. Oracle is unknown for new teams.
    matrices={}
    for method in METHODS:
        by_group=[]
        for constituent in groups.values():
            eligible=[x[method] for x in constituent if method in x]
            if eligible:
                by_group.append(np.mean(eligible,axis=0))
        if by_group:
            matrices[method]=np.array(by_group)
    estimate={m:dict(zip(('nll','top1','top3','rookQueenBrier'),v.mean(axis=0).tolist()))
              for m,v in matrices.items()}
    gain=matrices['fixed']-matrices['adaptive']
    return dict(clusters=len(groups),estimates=estimate,
                hiddenReplyLogGain=float(gain[:,0].mean()),interval95=interval(gain[:,0]),
                rookQueenBrierGain=float(gain[:,3].mean()),
                logGainOverPooled=estimate['pooled']['nll']-estimate['adaptive']['nll'])


def audit(domain):
    specs=read(OUT/(domain+'-inventory.json'))
    assert not ({s['opening'] for s in specs if s['split']=='fit'} &
                {s['opening'] for s in specs if s['split']=='test'})
    model=read(OUT/(domain+'-model.json'))
    events,moves=(reload_head(model[k]) for k in ('events','moves'))
    unseen=0
    expected={}
    for line in gzip.open(OUT/(domain+'-forecasts.jsonl.gz'),'rt'):
        game,ply,probs=json.loads(line)
        assert (game,ply) not in expected
        expected[game,ply]=probs
    games=[]
    examples=[]
    num=sum(len(v) for v in [expected])
    top_style=style_cases=0
    for s in specs:
        if s['split']!='test':
            continue
        path=ROOT/s['path']
        assert sha(path)==s['fileHash']
        frames=load_game(path)['frames']
        seats=[]
        for actor,style in enumerate(s['actors']):
            if style is None:
                continue
            name=COLORS[1-actor]
            views=[f[name] for f in frames]
            # Reconstruct a blind stream for this entire seat. Check no suffix or
            # hidden material can affect an earlier output.
            blind=dict(predict(views,actor,events,moves))
            if blind:
                middle=list(blind)[len(blind)//2]
                prefix=dict(predict(views[:middle+3],actor,events,moves))
                assert prefix[middle] == blind[middle]
            scores=defaultdict(list)
            for ply in range(actor,len(frames)-2,2):
                if ply<12 or views[ply]!=views[ply+1]:
                    assert (s['game'],ply) not in expected
                    continue
                saved=expected.pop((s['game'],ply))
                assert saved == blind.pop(ply)
                _,_,_,weights=map(np.array,saved)
                assert (weights>0).all() and abs(weights.sum()-1)<1e-8
                f,n=frames[ply:ply+2]
                uci=n['move']
                piece=f['board']['abcdefgh'.index(uci[0])+8*('12345678'.index(uci[1]))]
                assert piece.islower()==bool(actor)
                # An identical private diagram cannot show departure or arrival of
                # the moved piece. Verify both endpoints really were hidden.
                for offset in (0,2):
                    index=ord(uci[offset])-97+8*(int(uci[offset+1])-1)
                    assert f[name][index]==n[name][index]=='?'
                advanced=int(uci[3]) <=4 if actor else int(uci[3]) >=5
                label=4*PIECES.index(piece.lower())+2*int(advanced)+int(uci[2] in 'efgh')
                answers={k:np.array(v) for k,v in zip(METHODS,saved[:3])}
                if style in model['styles']:
                    idx=model['styles'].index(style)
                    # Reconstruct the head's private context independently.
                    enemy='pnbrqk' if actor else 'PNBRQK'
                    visible=sum(p!='?' for p in views[ply])
                    seen=sum(p in enemy[1:] for p in views[ply])
                    key=(actor, (ply>=12)+(ply>=32)+(ply>=64),
                         int(visible>=24)+int(visible>=36),min(seen,2))
                    oracle=moves.probabilities(key)[1][idx]
                    answers['oracle']=oracle
                    style_cases+=1
                    top_style+=int(np.argmax(weights)==idx)
                else:
                    unseen+=1
                for m,p in answers.items():
                    assert p.shape==(24,) and np.min(p)>0 and abs(p.sum()-1)<1e-8
                    order=np.argsort(-p,kind='stable')
                    danger=float(p[12:20].sum())
                    scores[m].append([-np.log(p[label]), int(order[0]==label),
                                      int(label in order[:3]),(danger-float(piece.lower() in 'rq'))**2])
                log_gain=np.log(answers['adaptive'][label]/answers['fixed'][label])
                examples.append(dict(game=s['game'],source=s['path'],ply=ply,hiddenMove=uci,
                                     piece=piece,fixed=float(answers['fixed'][label]),
                                     adapted=float(answers['adaptive'][label]),gain=float(log_gain)))
            assert not blind
            if scores:
                seats.append({m:np.mean(v,axis=0) for m,v in scores.items()})
        if seats:
            game_means={m:np.mean([seat[m] for seat in seats if m in seat],axis=0)
                        for m in METHODS if any(m in seat for seat in seats)}
            games.append(dict(game=s['game'],group=s['group'],opening=s['opening'],means=game_means))
    assert not expected and num==len(examples)
    groups={k:grouping(games,k) for k in ('group','opening')}
    counts=Counter(s['split'] for s in specs)
    return dict(splits=counts,scoredGames=len(games),scoredReplies=num,groups=groups,
                styles=len(model['styles']),knownStyleCases=style_cases,topStyleHits=top_style,
                unknownStyleCases=unseen,examples=[min(examples,key=lambda x:x['gain']),
                max(examples,key=lambda x:x['gain'])],
                passed=all(r['clusters']>=12 and r['interval95'][0]>0 and
                           r['logGainOverPooled']>0 and r['rookQueenBrierGain']>0 for r in groups.values()))


def main():
    receipt=read(OUT/'forecast-receipt.json')
    for path in [PLAN,Path(__file__).with_name('model.py'),Path(__file__).with_name('study.py')]:
        assert sha(path)==receipt[path.name]
    for name,digest in receipt.items():
        if (OUT/name).is_file():
            assert sha(OUT/name)==digest
    result={k:audit(k) for k in ('linux','public')}
    save(OUT/'review.json',dict(domains=result,passed=all(r['passed'] for r in result.values()),
                                forecastReceipt=sha(OUT/'forecast-receipt.json'),grader=sha(Path(__file__))))
    for domain,r in result.items():
        print(domain,r['scoredReplies'],r['groups'],r['passed'])


if __name__ == '__main__':
    main()
