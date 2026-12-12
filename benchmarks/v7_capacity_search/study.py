"""A paired 4/16M by 1/2s duel, followed by a gated matched opponent panel."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean,median
from unittest.mock import patch
import gzip,json,os,random,subprocess,sys,tempfile,threading
from zipfile import ZipFile
from candidate import ROOT,HERE,PROFILE,BASE,build,package,digest,replace
sys.path.insert(0,str(ROOT))
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.v7_hidden_mobility import field
from benchmarks.v6_tactical_sampler import package_release
from scripts.learning.process_tree import process_tree
save,read=engine.save,field.read
native_cmd=field.command
ARMS=('fast4','wide16','long4','wideLong16')
FIELD='sketch5-v7-obscuro-response-field-2026-11-23-v1'

def actor(p,s,side,out,dest):
    if s['color']!=side or s['arm']=='ordinary':
        return native_cmd(dict(p,id=FIELD),s,side,ROOT/'results'/FIELD,dest)
    a=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],out/'brain',tactical=True)
    knobs=['FOGITOS_EXACT_BELIEF=1','FOGITOS_WIDE_CAP='+str(int(s['arm'] in ('wide16','wideLong16'))),'FOGITOS_BANKED_SEARCH='+str(int(s['arm'] in ('long4','wideLong16')))]
    return [a[0],*knobs,*a[1:],'--laboratory']

def play(p,dest):
    peaks={};procs={};stop=threading.Event()
    original=field.ref.Bot
    class Observed(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            procs['white' if self.side else 'black']=self.proc.pid
    def monitor():
        while not stop.wait(.25):
            for side,pid in list(procs.items()):
                rss,_=process_tree(pid)
                peaks[side]=max(peaks.get(side,0),rss)
    t=threading.Thread(target=monitor);t.start()
    try:
        with patch.object(field,'command',actor),patch.object(field.ref,'Bot',Observed):
            field.play(p,dest)
    finally:
        stop.set();t.join()
    r=read(dest/'audited.json');arm=r['arm'];side=r['color']
    with gzip.open(dest/(side+'.jsonl.gz'),'rt') as f:rows=[t for t in map(json.loads,f) if t['decisionSource']!='prefix']
    timed=[t for t in rows if 'beliefSeconds' in t]
    if arm!='ordinary':
        assert all(t['combinedBelief'] and t['capacityLimit']==(16000000 if arm in ('wide16','wideLong16') else 4000000) for t in timed)
        for t in timed:
            avail=max(0,t['bank']-t['beliefSeconds'])
            intended=1+min(1,max(0,(avail-30)/60)) if arm in ('long4','wideLong16') and t['positions']>=32 else 1
            assert abs(t['refinementTarget']-min(intended,max(.01,(avail-.5)/2)))<.001
    r.update(rss=peaks,extended=sum(t.get('refinementTarget',0)>1.001 for t in timed),
             above4=sum(t['positions']>4000000 for t in timed),largestCommitted=max((t['positions'] for t in timed),default=0),
             pressure=max((t.get('pressureCaps',0) for t in timed),default=0),
             longest=max((t['beliefSeconds'] for t in timed),default=0),iterations=[t['iterations'] for t in timed if 'iterations' in t])
    save(dest/'audited.json',r)

def roster(p,stage):
    lines=p[stage+'Openings'];rivals=['v7'] if stage!='field' else ['v6','misty','greedy']
    arms=['wideLong16'] if stage=='safety' else ARMS if stage=='duel' else ['ordinary','wideLong16']
    for j,rival in enumerate(rivals):
        for i,opening in enumerate(lines):
            seed=p[stage+'Seed']+j*100+i
            for arm in arms:
                for color in field.SIDES:
                    yield dict(id=f'{rival}-{seed}-{arm}-{color}',seed=seed,color=color,arm=arm,opponent=rival,stage=stage,opening=opening,
                               whiteSeed=seed+100000*(i%2),blackSeed=seed+100000*(1-i%2))

def interval(groups,seed):
    rng=random.Random(seed); samples=sorted(mean(rng.choices(groups,k=len(groups))) for _ in range(6000))
    return [samples[149],samples[5849]]

def summary(rows,p):
    groups=defaultdict(list)
    for r in rows:groups[(r['opponent'],r['arm'])].append(r)
    result={};scores={}
    for (opp,arm),rr in groups.items():
        per=defaultdict(list)
        for r in rr:per[r['seed']].append(r['points'])
        assert all(len(v)==2 for v in per.values())
        values=[mean(v) for _,v in sorted(per.items())];scores[(opp,arm)]=values
        search=[i for r in rr for i in r['iterations']]
        result[opp+'-'+arm]=dict(games=len(rr),points=sum(r['points'] for r in rr),ci95=interval(values,p['bootstrapSeed']),
             wdl=dict(Counter(str(r['points']) for r in rr)),forfeits=sum(bool(r['forfeit']) for r in rr),
             highestRSSMiB=max(r['rss'].get(r['color'],0) for r in rr)/2**20,longestUpdate=max(r['longest'] for r in rr),
             extendedTurns=sum(r['extended'] for r in rr),gamesOver4M=sum(r['above4']>0 for r in rr),
             pressureGames=sum(r['pressure']>0 for r in rr),peakBoards=max(r['largestCommitted'] for r in rr),
             medianIterations=median(search) if search else None)
    contrasts={}
    for opp in set(r['opponent'] for r in rows):
        for a,b in [('wideLong16','fast4'),('long4','fast4'),('wide16','fast4'),('wideLong16','long4'),('wideLong16','ordinary')]:
            if (opp,a) in scores and (opp,b) in scores:
                diff=[x-y for x,y in zip(scores[opp,a],scores[opp,b],strict=True)]
                contrasts[opp+' '+a+' minus '+b]=dict(delta=mean(diff),ci95=interval(diff,p['bootstrapSeed']))
    return dict(scores=result,pairedContrasts=contrasts)

def capacity_probes(p,out,lanes):
    prog=(ROOT/'benchmarks/v6_belief_parallel/probe.cpp').read_text()
    prog=replace(prog,'std::string(argv[2])=="white",4000000','std::string(argv[2])=="white",wideCap?16000000:4000000')
    prog=replace(prog,'(parallel?parallel_observe:fb_observe)','engineObserve<true,true>')
    prog=replace(prog,"<<pool.generated<<'\\n'","<<pool.generated<<' '<<pressureCaps<<' '<<distinctPeak<<'\\n'")
    source=out/'capacity-probe.cpp';source.write_text('#include "sources/belief.cpp"\n'+prog)
    exe=out/'cap-probe';subprocess.run(['c++','-O3','-std=c++17',source,'-o',exe],check=True)
    def run(idx,case):
        stop=case['turn']; later=dict(case,turn=stop+1)
        inputs=engine.transcript(later);expected=len(inputs.splitlines())
        report={}
        for wide in ([False,True] if idx%2==0 else [True,False]):
            raw=subprocess.run(['taskset','-c',str(lanes[idx%len(lanes)][0]),'prlimit','--as=4294967296','--',exe,'combined',case['side'],str(case['seed'])],input=inputs,text=True,capture_output=True,timeout=600,env=dict(os.environ,FOGITOS_WIDE_CAP=str(int(wide))))
            if raw.returncode:raise RuntimeError(raw.stderr[-800:])
            logs=[line.split() for line in raw.stdout.splitlines()]
            assert len(logs)==expected
            cut=len(engine.transcript(case).splitlines())
            report[str(wide)]=dict(atCrossing=int(logs[cut-1][5]),atNext=int(logs[-1][5]),pressure=int(logs[-1][11]),
                maxDistinct=int(logs[-1][12]),peakRSSMiB=max(int(v[1]) for v in logs)/1024,
                crossingSeconds=float(logs[cut-1][0]),followingSeconds=sum(float(x[0]) for x in logs[cut:]))
            (out/f'capacity-{idx}-{int(wide)}.txt').write_text(raw.stdout)
        assert report['False']['atCrossing']==262144
        return dict(case=case,arms=report)
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(run,range(len(p['probes'])),p['probes']))

def archive_check(p,out):
    name='fogitos-cap16-search2-rc1.zip';dest=out/name
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        parent=Path(tmp)/'parent.zip';package_release.build(parent)
        h=package(parent,out,dest)
        deployed=Path(tmp)/'player'
        with ZipFile(dest) as z:z.extractall(deployed)
        subprocess.run(['bash',str(deployed/'build.sh')],cwd=deployed,check=True,stdout=subprocess.DEVNULL)
        evidence={}
        for side in field.SIDES:
            log=out/('package-'+side+'.jsonl')
            candidate=['bash',str(deployed/'run.sh'),'--seed',str(p['probeSeed']),'--metrics',str(log)]
            rival=[sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed',str(p['probeSeed']+1)]
            game=field.ref.run_match(*( [candidate,rival] if side=='white' else [rival,candidate]),base=180,increment=2,max_plies=16,match_id='rc1-package-'+side)
            if game.get('failedSide'):raise RuntimeError(str(game.get('privateDiagnostics',{}))[-1200:])
            logs=[json.loads(l) for l in log.read_text().splitlines()];t=[v for v in logs if v.get('combinedBelief')]
            assert len(t)>=1 and all(v['capacityLimit']==16000000 for v in t)
            evidence[side]=dict(plies=len(game['frames'])-1,extended=sum(v['refinementTarget']>1 for v in t))
        assert sum(v['extended'] for v in evidence.values())>0
    save(out/'package.json',dict(file=name,sha256=h,entryPoint=evidence))


def run(p,path):
    out=ROOT/p['output']
    for name,expected in (p['hashes'] | p['remoteHashes']).items():
        assert engine.digest(ROOT/name)==expected,name
    out.mkdir(exist_ok=False)
    save(out/'protocol.json',p)
    receipt=build(out)
    save(out/'build.json',receipt)
    allocation=field.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    lanes=field.bank.shared.bounded.LANES=allocation['lanes']
    save(out/'allocation.json',allocation)
    def check(i):
        dest=out/'isolation'/str(i);dest.mkdir(parents=True)
        proc=field.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--lane',dest],dest/'worker',i,timeout=120)
        return proc['returncode']==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        assert all(list(pool.map(check,range(len(lanes)))))
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    for side in field.SIDES:
        dest=out/'parity'/side;dest.mkdir(parents=True)
        save(dest/'result.json',field.jobs.probe(p,dest,dict(stage='parity',white=side=='white',seed=p['probeSeed'])))
    archive_check(p,out)
    print('Sealed package, both wire tests and default parity passed',flush=True)
    probes=capacity_probes(p,out,lanes)
    save(out/'capacity.json',probes)
    if not any(v['arms']['True']['atCrossing']>4000000 for v in probes):
        save(out/'result.json',dict(status='capacity diagnostic failed',games=0))
        return
    summaries={}
    for stage in ('safety','duel','field'):
        scheduled=list(roster(p,stage))
        expected={r['id']:r for r in scheduled}
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(p,path,stage,scheduled,lanes)
        assert len(rows)==len(expected)==len({r['id'] for r in rows})
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        assert all(r.get('forfeit') or all(r['rss'].get(c,0)>0 for c in field.SIDES) for r in rows)
        report=summary(rows,p);summaries[stage]=report;save(out/(stage+'-summary.json'),report)
        print(stage,report,flush=True)
        high=max(max(r['rss'].values(),default=0) for r in rows)
        if high>=4*2**30 or (stage=='safety' and any(r['forfeit'] for r in rows)):break
        if stage=='duel':
            primary=report['scores']['v7-wideLong16']
            if primary['points']<=primary['games']/2 or primary['forfeits']:break
    assert engine.digest(out/'brain')==receipt['brain']
    save(out/'result.json',dict(status='complete',stages=summaries,package=read(out/'package.json')))


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(plan['id']):run(plan,path)
    elif sys.argv[2]=='--lane':
        with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan,Path(sys.argv[2]))
