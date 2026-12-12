"""One fixed private prefix with component fingerprints and optional capacity-clock ablation."""
import hashlib,json,os,runpy,shutil,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'rc19-transition-reuse-feasibility-20261202-v1'
AUDIT=HERE.parent/'rc18-carry-selection-audit-20261201-v1'
ARCHIVE=HERE.parent/'rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19'
PKG=HERE/'diagnostic'
NAMES=['poolBoards','poolWeights','rootBoards','rootIdentities','rootValuesTerminalTrail','childActions','rootWeightsGift',
       'childBoards','childIdentities','childTerminalTrail','childValues','groupMembership','groupAlt','groupPrior','groupReachChance']

def save(n,j):
    with (HERE/n).open('x') as f:json.dump(j,f,indent=2)

def exact_replace(path,old,new):
    s=path.read_text()
    if s.count(old)!=1: raise ValueError(old)
    path.write_text(s.replace(old,new))

def replay(arm,freeze):
    sys.path.insert(0,str(PKG));sys.path.insert(1,str(AUDIT))
    from enroll import private_turns
    import player
    os.chdir(PKG)
    os.environ.update(runpy.run_path(str(PKG/'launch.py'))['DEFAULTS'])
    os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_BELIEF_THREADS='1',FOW_ENGINE_SECONDS='30',
                      FOW_CARRY_BENCH='34',FOW_CARRY_WITNESS='1',FOW_CARRY_TRANSITIONS=str(arm),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(PKG/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_MODEL=str(PKG/'model'),OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    if freeze:os.environ['FOW_DIAG_STATIC_CAP']='1'
    if not runpy.run_path(str(PKG/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:raise RuntimeError('THP')
    case=next(c for c in json.loads((AUDIT/'enrollment.json').read_text())['cases'] if c['pair']==201)
    turns=private_turns(ARCHIVE,case)[:31]
    args=SimpleNamespace(brain=str(PKG/'bin/brain'),engine=str(PKG/'bin/stockfish14'),seed=4124000202,rounds=4)
    worker=player.Worker(args,'candidate','w')
    rows=[]
    try:
        for seq,t in enumerate(turns,1):
            end=time.monotonic()+t['bank']-min(2.,t['bank']/4)
            worker.send(player.wire(seq,'-',t['move'],t['bank'],end,t['views']))
            m=worker.read(end)
            if not m or (m['seq'],m['choice'])!=(seq,t['move']):raise ValueError('Private history/clock')
            cols=dict(zip(NAMES,m['components'].rstrip(',').split(',')))
            if len(cols)!=len(NAMES): raise RuntimeError('Columns')
            rows.append(dict(seq=seq,fields=cols,**{k:m.get(k) for k in ('benchWitness','positions','engineBoards','engineFailures','stockfishCalls','beliefCapacity','beliefTrims','observedCapacity','privateTrim','poolTrace','benchChoice','transitionHits','droppedOnPath')}))
    finally:worker.close()
    return rows

def main():
    if any(k.startswith('FOW_') for k in os.environ):raise RuntimeError('Ambient engine override')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    sys.path.insert(0,str(HERE.parent/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available,trial
    if not (OLD/'error.json').exists():raise ValueError('no failure')
    originals={}
    for x in ['error.json','stock-201-white-0.json','qualification.json','instrumented/native/brain.cpp','instrumented/native/search.hpp','instrumented/bin/brain','instrumented/native/belief.cpp','instrumented/native/verify.hpp','instrumented/native/transitions.hpp']:
        originals[x]=hashlib.sha256((OLD/x).read_bytes()).hexdigest()
    slots=[]
    while not slots:
        slots=available(1,[])
        if not slots:time.sleep(8)
    lane,locks=slots[0];os.sched_setaffinity(0,lane)
    save('start.json',dict(cpus=lane,pid=os.getpid(),source=originals))
    shutil.copytree(OLD/'instrumented',PKG)
    n=PKG/'native';shutil.copyfile(HERE/'fields.hpp',n/'fields.hpp')
    exact_replace(n/'search.hpp','#include "verify.hpp"','#include "verify.hpp"\n#include "fields.hpp"')
    exact_replace(n/'search.hpp','std::string witness;','std::string witness,components;')
    exact_replace(n/'search.hpp','witness=transition_witness();','{witness=transition_witness();components=component_witness(belief);}')
    exact_replace(n/'search.hpp','m.text("benchWitness",witness);','m.text("benchWitness",witness);m.text("components",components);')
    exact_replace(n/'brain.cpp','auto started=now();','std::ostringstream caps,trims,viewsig;auto started=now();')
    exact_replace(n/'brain.cpp','bank-(now()-started)','bank-(std::getenv("FOW_DIAG_STATIC_CAP") ? 0. : now()-started)')
    exact_replace(n/'brain.cpp','if(fb_observe(&bot->belief,v.c_str(),0.)){','caps<<bot->belief.capacity<<",";if(fb_observe(&bot->belief,v.c_str(),0.)){')
    exact_replace(n/'brain.cpp','bot->peak=std::max(bot->peak,bot->belief.states.size());',
                  'trims<<bot->belief.trims<<",";{uint64_t h=0;for(const auto& s:bot->belief.states)h=h*1099511628211ULL+Hash{}(s);viewsig<<h<<",";}bot->peak=std::max(bot->peak,bot->belief.states.size());')
    exact_replace(n/'brain.cpp','m.set("beliefSeconds",elapsed);','m.text("observedCapacity",caps.str());m.text("privateTrim",trims.str());m.text("poolTrace",viewsig.str());m.set("beliefSeconds",elapsed);')
    def run(*args):return subprocess.check_output(['prlimit','--as=8589934592','--','timeout','--kill-after=5s','10m',*map(str,args)],text=True)
    run('c++','-std=c++17','-pthread','-O3',n/'brain.cpp','-o',PKG/'bin/brain')
    for i,(arm,freeze) in enumerate([(0,0),(0,0),(1,0),(1,0),(0,1),(1,1)]):
        save(f'prefix-{i}.json',dict(arm=arm,fixedCapacity=freeze,rows=json.loads(run(trial.PY,'-B',__file__,'replay',arm,freeze))))
    save('complete.json',dict(cases=1,replays=6,turns=31))
    for h in locks:h.close()

if __name__=='__main__':
    if len(sys.argv)>1:print(json.dumps(replay(int(sys.argv[2]),int(sys.argv[3]))))
    else:
        try:main()
        except Exception as e:save('error.json',dict(error=repr(e)));raise
