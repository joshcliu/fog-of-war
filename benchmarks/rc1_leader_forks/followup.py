"""Fork the second action only when Fogitos receives precisely the expert's next pair of board views."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.rc1_leader_forks import study as fork
from benchmarks.v5_deadline_reserve.study import gz, read
shared=fork.shared


def enroll(p):
    original=read(ROOT/p['parentPlan'])
    archive=ROOT/original['output']
    assert read(archive/'protocol.json')==original
    assert (archive/'summary.json').is_file()
    usable=read(archive/'admission.json')['eligible']
    selected=[];coverage={};counts=Counter()
    for i,c in enumerate(original['cases']):
        if c['game'] not in usable:continue
        b=len(c['history'])
        teacher=p['demonstrations'][c['game']]
        for j,panel in enumerate(('v5','rc1')):
            key=c['game']+'-'+panel
            f=gz(archive/'play'/key/'expert'/'replay.json.gz')['frames'][:b+4]
            assert f[:b+1]==fork.frames(c) and f[b+1]['move']==c['expert']
            if teacher is None or len(f)<b+4: reason='terminal'
            elif [f[n][c['side']] for n in (b+1,b+2)]!=teacher['views']:reason='differentViews'
            elif f[b+3]['move']==teacher['followup']:reason='sameMove'
            else:reason='eligible'
            counts[reason]+=1;coverage[key]=reason
            if reason!='eligible':continue
            updated=dict(c,history=[v['move'] for v in f[1:b+3]],clocks=[v['clocks'] for v in f[:b+3]],
                         framesDigest=fork.digest(f[:b+3]),afterClock=f[b+3]['clocks'],turn=c['turn']+1,
                         native=f[b+3]['move'],expert=teacher['followup'])
            assert fork.frames(updated)==f[:b+3]
            seed=p['seedStart']+4*i+2*j
            branches=list(fork.BRANCHES);random.Random(seed).shuffle(branches)
            selected.append(dict(id=key,case=updated,game=c['game'],panel=panel,seed=seed,order=branches))
    return selected,dict(categories=coverage,counts=counts)


def enough(p,items):
    counts=Counter(r['panel'] for r in items)
    return len({r['game'] for r in items})>=p['minOpenings'] and min(counts[d] for d in ('v5','rc1'))>=p['minPerDefender']


def run(path):
    p=read(path);out=ROOT/p['output']
    if len(sys.argv)>2:
        stage,d=sys.argv[2],Path(sys.argv[3]);s=read(d/'spec.json');c=s['case']
        if stage=='qualify':
            shared.save(d/'assessment.json',fork.validate_prefix(p,c,s['panel'],s['seed'],d))
        elif stage=='play':
            ref=read(out/'qualify'/s['id']/'assessment.json')['prefix']
            for branch in s['order']:
                job=d/branch;job.mkdir()
                shared.save(job/'score.json',fork.play(p,c,s['panel'],s['seed'],branch,job,ref))
            shared.save(d/'paired.json',dict(id=s['id'],game=s['game'],panel=s['panel'],
                **{b:read(d/b/'score.json') for b in fork.BRANCHES}))
        else:raise ValueError(stage)
        return
    for name,h in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False);shared.save(out/'protocol.json',p)
    specs,coverage=enroll(p);shared.save(out/'selection.json',dict(cases=specs,**coverage))
    if not enough(p,specs):
        shared.save(out/'closure.json',dict(reason='too few matched follow-up decisions',counts=coverage['counts']))
        return
    fork.qualify(p,out)
    alloc=shared.hardware(p['resources'],min(32,len(specs)));shared.bounded.LANES=alloc['lanes']
    shared.save(out/'allocation.json',alloc);(out/'slots').mkdir()
    for n in range(6):(out/'slots'/str(n)).touch()
    random.Random(p['seedStart']).shuffle(specs)
    def run_stage(stage,items):
        def worker(s,lane):
            d=out/stage/s['id'];d.mkdir(parents=True)
            shared.save(d/'spec.json',s)
            result=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,stage,d],d/'worker',lane,
                                              timeout=1600 if stage=='qualify' else 3200)
            if result['returncode']:raise RuntimeError((d/'worker/stderr.txt').read_text()[-1300:])
            row=read(d/('assessment.json' if stage=='qualify' else 'paired.json'))
            row.pop('prefix',None);return dict(row,id=s['id'],ok=True)
        def record(r):
            with (out/(stage+'.jsonl')).open('a') as f:print(json.dumps(r),file=f)
            print(stage,r.get('id'),r.get('ok'),r.get('error',''),flush=True)
        rows=shared.schedule(items,alloc['lanes'],worker,record)
        assert len(rows)==len(items) and all(r['ok'] for r in rows)
        return rows
    warm=run_stage('qualify',specs);ready={r['id'] for r in warm if r['eligible']}
    usable=[s for s in specs if s['id'] in ready]
    shared.save(out/'admission.json',dict(eligible=sorted(ready),excluded=sorted({s['id'] for s in specs}-ready)))
    if not enough(p,usable):
        shared.save(out/'closure.json',dict(reason='too few reconstructable follow-up decisions'))
        return
    rows=run_stage('play',usable)
    stats={d:fork.summary([r for r in rows if r['panel']==d]) for d in ('v5','rc1')}
    stats['combined']=fork.summary(rows)
    families={}
    for r in rows:families.setdefault(r['game'],[]).append(r['expert']['points']-r['native']['points'])
    effect=sum(sum(ds)/len(ds) for ds in families.values())/len(families)
    stats['familyMeanGain']=effect
    stats['designPolicy']=(effect>=.1 and stats['combined']['paired95'][0]>0 and stats['combined']['forfeits']==0
                           and all(stats[d]['expert']>stats[d]['native'] for d in ('v5','rc1')))
    shared.save(out/'summary.json',stats)

if __name__=='__main__':run(Path(sys.argv[1]).resolve())

