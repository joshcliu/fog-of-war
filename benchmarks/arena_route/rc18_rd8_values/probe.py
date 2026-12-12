"""Single read-only post-choice probe for White decision 42 of archive pair 333."""
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
RUN=HERE.parent/'rc18-quiet-frontier-20261202-v1'
OLD=RUN/'private-two-case-highwork-v1'
PKG=RUN/'v11-rc18'
CASE=(333,'white',42)
PRIVATE='57be43eeb71da3795e18ef9573f038b6dfe6d33297ed645d8687e05895b71819'
REPLAY='05808c11c35e3316c169d12c52802d38ead565ae584fe4be11b90df15d752429'
ARCHIVE_WORKER='5331ebf67e912679da937ebaedb6d783d9cdc42beb355ee478e2a3e281ea8c13'
SOURCE='e09d090ebc79519d11ffffaa1c26e58adf0cfd5c1453e8c5b7685aaa8c88dd15'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(name,x):
    with (HERE/name).open('x') as f:json.dump(x,f,indent=2)
def reference():
    sys.path.insert(0,str(OLD))
    import trace_private
    if sha(OLD/'trace_private.py')!=ARCHIVE_WORKER:raise RuntimeError('archived harness mismatch')
    trace_private.HERE=HERE
    return trace_private
def main():
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('ambient worker options')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    sys.path.insert(0,str(HERE.parent/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available,trial
    trial.verify(PKG,'b411be6510afc15298455b122cfb0d6e8e65f2633c17af2f84f417ed13cb228d')
    ref=reference();case,grading=ref.case_data(*CASE)
    if ref.sha(json.dumps(case).encode())!=PRIVATE or grading['replaySHA256']!=REPLAY:raise ValueError('case identity mismatch')
    receipt=json.loads((OLD/'receipt.json').read_text())
    if receipt['targetAttempts']!=5200 or receipt['targetRounds']['white']!=135:raise ValueError('work changed')
    if sha(OLD/'candidate-native/search.hpp')!=SOURCE:raise ValueError('archived instrumented source changed')
    slots=[]
    while not slots:
        slots=available(1,[])
        if not slots:time.sleep(10)
    lane,locks=slots[0];os.sched_setaffinity(0,lane)
    put('start.json',dict(lane=lane,case=CASE,privateSHA256=PRIVATE,replaySHA256=REPLAY,seed=ref.SEED,
                           sourceSHA256=SOURCE,oldTraceSHA256=sha(OLD/'333-candidate/roots.tsv')))
    shutil.copytree(OLD/'candidate-native',HERE/'native')
    h=HERE/'native/search.hpp';src=h.read_text();key='        root_board_values.assign(actual->actions.size(),Vec());'
    if src.count(key)!=1:raise ValueError('post-choice injection mismatch')
    h.write_text(src.replace(key,(HERE/'values.inc').read_text()+key))
    def run(*args,data=None):
        subprocess.run(['prlimit','--as=8589934592','--','timeout','--kill-after=5s','18m',*map(str,args)],input=data,check=True)
    run('c++','-O3','-std=c++17','-pthread',HERE/'native/brain.cpp','-o',HERE/'candidate-brain')
    put('build.json',dict(sha256=sha(HERE/'candidate-brain'),source=sha(h),oldBrain=sha(OLD/'candidate-brain')))
    (HERE/'333-candidate').mkdir()
    run(trial.PY,'-B',HERE/'probe.py','private',data=json.dumps(case).encode())
    turns=json.loads((HERE/'333-candidate/decisions.json').read_text());t=turns[-1]
    if len(turns)!=42 or t['positions']!=14 or t['postmortemAttempts']!=5200 or t['iterations']!=145:raise ValueError(t)
    old_rows=(OLD/'333-candidate/roots.tsv').read_text().splitlines();new_rows=(HERE/'333-candidate/roots.tsv').read_text().splitlines()
    fens=lambda rows:{r.split('\t')[4] for r in rows if r.startswith('root\t')}
    if fens(new_rows)!=fens(old_rows) or len(fens(new_rows))!=14:raise ValueError('distinct FEN set mismatch')
    acts=[r.split('\t') for r in (HERE/'values.tsv').read_text().splitlines() if r.startswith('action\t')]
    rank=sorted(((float(r[2]),r[1]) for r in acts if r[1]!='d7d8'),key=lambda pair:(-pair[0],pair[1]))
    put('decision.json',dict(alternative=rank[0][1],actualSolverUtility=rank[0][0],rank=rank,chosen=t['choice'],
                             rebuild=t,priorTraceFullMatch=new_rows==old_rows,distinctFENs=14,outcomesUsed=False))
    for h in locks:h.close()
if __name__=='__main__':
    if len(sys.argv)>1:
        os.environ['FOW_RD8_VALUES']=str(HERE/'values.tsv')
        reference().worker('candidate',json.load(sys.stdin),HERE/'333-candidate')
    else:
        try:main()
        except Exception as e:put('error.json',dict(error=repr(e)));raise
