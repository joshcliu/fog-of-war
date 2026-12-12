"""Score sealed forecasts against independent rule checks, observed lines and paired terminal points."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import random
from statistics import mean,median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.forcing_lines.oracle import evaluate
from benchmarks.submission_composition.study import read,save,sha

ARMS=('original','small','immediate','full')


def summarize(rows,seed):
    totals={}
    for op in ('release','misty-resolve'):
        totals[op]={arm:sum(r['points'][op][r['picks'][arm]] for r in rows) for arm in ARMS}
    differences={}
    for arm in ARMS[:-1]:
        delta=[sum(v[r['picks']['full']]-v[r['picks'][arm]] for v in r['points'].values())/8 for r in rows]
        rng=random.Random(seed)
        boot=sorted(mean(rng.choices(delta,k=len(delta))) for _ in range(20000))
        differences[arm]=dict(mean=mean(delta),interval=[boot[499],boot[19499]],
                              switches=sum(r['picks']['full']!=r['picks'][arm] for r in rows))
    counts=sum((Counter(r['observed']) for r in rows),Counter())
    warnings=[a for r in rows for a in r['labels'] if a['sharedWarning']]
    time_samples=[t for r in rows for t in r['times']]
    return dict(cases=len(rows),covered=sum(bool(r['labels']) for r in rows),branches=len(rows)*16,
                denominatorPerOpponent=len(rows)*4,points=totals,effects=differences,
                choicesWithAddedRisk=len(warnings),actualBoardProvesScript=sum(a['actualAdditional'] for a in warnings),
                observed=dict(counts),medianSecondsPerAction=median(time_samples) if time_samples else None,
                passed=all(t['full']>max(t['original'],t['immediate']) for t in totals.values())
                 and all(differences[arm]['interval'][0]>0 for arm in ('original','immediate')))


def audit(p):
    out=ROOT/p['output']
    seals=read(out/'sealed.json')
    assert len(seals)==len(p['inputs'])
    source={panel:read(ROOT/file) for panel,file in p['panels'].items()}
    schedules={panel:{(j['parent'],j['opponent'],j['repeat'],j['action']):j for j in s['jobs']} for panel,s in source.items()}
    rows=[]
    for i,filename in enumerate(p['inputs']):
        req=read(ROOT/filename)
        file=out/f'case-{i:03d}/choice.json'
        assert sha(file)==seals[str(i)]
        c=read(file);key=c['origin'];panel=c['panel'];plan=source[panel];old=plan['cases'][str(key)]
        assert (req['actions'],req['panel'],req['origin'])==(c['actions'],panel,key)
        folder=ROOT/plan['discovery']/old['id']
        board=FowBoard()
        for event in read(folder/'prefix.json'):
            board.push_uci(event['move'])
        assert observation(board,board.turn)==req['private']['observations'][-1]
        fen=board.fen(en_passant='fen',promoted=True)
        losing='0-1' if board.turn else '1-0'
        labels=[]
        for action,v in zip(c['actions'],c['reports']):
            truth=evaluate([fen],action,v['script'])
            labels.append(dict(action=action,script=v['script'],sharedWarning=v['shared']>v['immediate'],
                               actualAdditional=truth['shared']>truth['immediate'],actualImmediate=bool(truth['immediate']),
                               sampleLoss=v['shared'],immediate=v['immediate'],confirmSize=c['usable'][1]))
        points={}
        obs=Counter()
        examples=[]
        for op in ('release','misty-resolve'):
            points[op]=[0.,0.]
            for repeat in range(4):
                receipts=[]
                for a in (0,1):
                    j=schedules[panel][key,op,repeat,a]
                    branch=ROOT/plan['output']/f"branch-{j['index']:04d}"
                    r=read(branch/'result.json')
                    assert r['status']=='complete' and r['job']==j
                    receipts.append((j['seed'],r['receipt']))
                    points[op][a]+=.5 if r['result']=='1/2-1/2' else float(r['result']!=losing)
                    with (branch/'moves.jsonl').open() as f:
                        seq=[json.loads(line)['move'] for _,line in zip(range(5),f)]
                    assert seq[0]==c['actions'][a]
                    if labels:
                        l=labels[a];hit=r['result']==losing and r['plies']<=5 and r['reason']=='King capturable'
                        if not l['actualImmediate']:
                            warn=l['sharedWarning']
                            obs['warned' if warn else 'quiet']+=1
                            obs['TP' if warn and hit else 'FP' if warn else 'FN' if hit else 'TN']+=1
                            if warn and len(seq)>1 and seq[1]==l['script'][0]:
                                obs['attackerPlayedFirst']+=1
                                if l['script'][1] and len(seq)>3 and seq[3]==l['script'][1]:
                                    obs['attackerPlayedBoth']+=1
                            if warn and hit and not examples:
                                examples.append(dict(folder=str(branch.relative_to(ROOT)),sequence=seq,action=a))
                assert receipts[0]==receipts[1]
        rows.append(dict(index=i,origin=key,panel=panel,worlds=c['worlds'],usable=c['usable'],
                         picks=dict(original=0,small=c['small'],immediate=c['immediate'],full=c['full']),
                         points=points,observed=dict(obs),examples=examples,labels=labels,
                         times=[e['totalSeconds'] for e in c['reports']]))
    panels={panel:summarize([r for r in rows if r['panel']==panel],p['seed']+10) for panel in source}
    return dict(seal=sha(out/'sealed.json'),panels=panels,qualifiedForPlayingCheckpoint=panels['transfer']['passed'],cases=rows)


if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('independently score forcing-line forecasts and completed games'):
        report=audit(p)
        dest=ROOT/p['output']/'terminal-audit.json'
        if dest.exists():assert read(dest)==report
        else:save(dest,report)
        print(json.dumps(report['panels'],indent=2))
