"""Adjudicate terminal telemetry freezes and play only unstarted branches of the locked fork study."""
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from pathlib import Path
import gzip
import json
import os
import random
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.rc1_escape_forks import study as original
from benchmarks.v5_deadline_reserve.player import wire

shared=original.shared
read=original.read
COLORS=original.COLORS
KEYS=('positions','rootWorlds','offPathWorlds','iterations','expansions','strategy')


def rows(path):
    if Path(str(path)+'.gz').exists():
        with gzip.open(str(path)+'.gz','rt') as f:return list(map(json.loads,f))
    with path.open() as f:return list(map(json.loads,f))


def prefix_again(p,c,job,side):
    # Use the same native worker, actual seed, private views, forced actions, four
    # rounds and synthetic 1200-second prefix bank as the game that already ended.
    frames=original.gz(job/'replay.json.gz')['frames']
    seat=COLORS.index(side)
    cmd=[ROOT/p['reserveBrain'],'candidate',side[0],str(c['forkSeed']+seat),ROOT/p['stockfish'],'0']
    out=[];previous=-1
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        assert child.stdout.readline().strip()==b'READY'
        for i,ply in enumerate(range(seat,c['boundary']+1,2)):
            action=frames[ply+1]['move']
            views=[f[side] for f in frames[previous+1:ply+1]]
            child.stdin.write(wire(i+1,'-',action,1200.,time.monotonic()+1800.,views));child.stdin.flush()
            row=json.loads(child.stdout.readline())
            assert row['choice']==action and not row['empty'] and not row['overflowUpdates']
            out.append({k:row[k] for k in KEYS})
            previous=ply
        child.stdin.close();assert child.wait(timeout=15)==0
    return out


def audit(p,c,job):
    assert read(job/'case.json')==c
    rc=read(job/'receipt.json')
    assert rc['boundary']==c['boundary'] and rc['action']==c[job.name] and rc['roles']==['RC1','RC1']
    for i,cmd in enumerate(rc['commands']):
        assert cmd[cmd.index('--brain')+1].endswith('/'+p['reserveBrain'])
        assert cmd[cmd.index('--engine')+1].endswith('/'+p['stockfish'])
        assert int(cmd[cmd.index('--seed')+1])==c['forkSeed']+i and '--laboratory' in cmd
    olddir=ROOT/c['archive'];old=original.gz(olddir/'replay.json.gz')['frames']
    g=original.gz(job/'replay.json.gz');new=g['frames'];seq=c['boundary']
    original.audit_frames(g,10000)
    assert len(new)>=seq+2 and new[:seq+1]==old[:seq+1]
    assert new[seq+1]['move']==rc['action'] and new[seq+1]['clocks']==old[seq+1]['clocks']
    assert rc['clockAtFork']==old[seq]['clocks'] and rc['clockAfterForced']==old[seq+1]['clocks']
    prefixes={}; missing=[];tactics={}
    for i,side in enumerate(COLORS):
        ts=rows(job/(side+'.jsonl'));prior=rows(olddir/(side+'.jsonl'))
        actions=[f['move'] for f in new[1+i::2]]
        common=min(len(actions),len(ts))
        assert len(actions)-1<=len(ts)<=len(actions)+int(g.get('failedSide')==side)
        assert [r['move'] for r in ts[:common]]==actions[:common]
        n=len(range(i,seq+1,2));prefix=ts[:n]
        assert len(prior)>=n and all(r['decisionSource']=='prefix' and r['overflowUpdates']==0 for r in prefix)
        assert all(t['positions']==a['positions'] for t,a in zip(prefix,prior))
        measured=[{k:r[k] for k in KEYS} for r in prefix]
        if len(measured)<n:
            # Only the last accepted publication of this seat can be missing.
            # Its process group receives no further thinking time before a terminal board.
            assert len(measured)==n-1 and len(actions)==n and not g.get('failedSide')
            assert g['reason'] in ('King capturable','Threefold repetition','50-move rule','No legal moves')
            canonical=prefix_again(p,c,job,side)
            assert canonical[:-1]==measured and canonical[-1]['positions']==prior[n-1]['positions']
            measured=canonical
            missing.append(dict(side=side,ply=2*(n-1)+i+1,acceptedMove=actions[-1]))
        prefixes[side]=measured
        if side==c['side']:
            tactics=dict(originalOffPath=prior[n-1]['offPathWorlds'],reconstructedOffPath=measured[-1]['offPathWorlds'])
    result=g['result'];points=.5 if result=='1/2-1/2' else float((result=='1-0')==(c['side']=='white'))
    record=dict(ok=True,game=c['game'],branch=job.name,points=points,result=result,failed=g.get('failedSide'),
                reason=g['reason'],plies=len(new)-1-seq,immediate=g['reason']=='King capturable' and len(new)==seq+2)
    if (job/'score.json').exists():assert record==read(job/'score.json')
    return dict(score=record,prefixes=prefixes,reconstructed=missing,telemetry=tactics)


def play_once(p,job):
    try:
        original.play(p,job)
    except AssertionError as error:
        # Only the already identified postgame publication-length assertion is admissible.
        import traceback
        last=traceback.extract_tb(error.__traceback__)[-1]
        if Path(last.filename).resolve()!=Path(original.__file__).resolve() or last.line!='assert len(ts)>=minimum and len(prior)>=prefix_n':
            raise


def run(path):
    p=read(path);prev=ROOT/p['originalOutput'];out=ROOT/p['output'];out.mkdir(exist_ok=False)
    for n,h in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/n)==h,n
    shared.save(out/'protocol.json',p)
    sealed=read(prev/'selection.json')['cases'];assert len(sealed)==54
    historical=read(prev/'allocation.json')['lanes']
    # The dispatcher is intentionally pinned to four CPUs. Only game subprocesses
    # take the allocated lanes. Verify the exact same taskset call each game uses.
    for mask in historical:
        expected=','.join(map(str,sorted(mask)))
        cmd=['taskset','-c',expected,sys.executable,'-c',
             "import os;print(','.join(map(str,sorted(os.sched_getaffinity(0)))))"]
        assert subprocess.check_output(cmd,text=True).strip()==expected
    assert len(set(x for mask in historical for x in mask))==sum(map(len,historical))
    shared.bounded.LANES=historical
    alloc=shared.hardware(p['resources'],len(historical))
    assert len(alloc['lanes'])>=len(historical),'insufficient memory for locked lanes'
    shared.save(out/'allocation.json',dict(measured=alloc,usedOriginalLanes=historical))
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()

    def adjudicate(c,lane):
        dest=out/'pairs'/c['game'];dest.mkdir(parents=True,exist_ok=False)
        order=['risk','escape'];random.Random(c['forkSeed']).shuffle(order)
        values={}; provenance={}
        for branch in order:
            old=prev/'pairs'/c['game']/branch
            if old.exists():
                assert (old/'replay.json.gz').is_file()
                origin=old
                provenance[branch]='initial'
            else:
                origin=dest/branch;origin.mkdir(exist_ok=False);shared.save(origin/'case.json',c)
                done=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--play',origin],origin/'worker',lane,timeout=2100)
                if done['returncode']:raise RuntimeError((origin/'worker/stderr.txt').read_text()[-1600:])
                provenance[branch]='continuation'
            # Reconstruction runs in a pinned subprocess in both old and new cases.
            auditdir=dest/('audit-'+branch)
            cmd=[sys.executable,'-Bu',__file__,path,'--audit',origin,auditdir/'report.json']
            done=shared.bounded.run_logged(cmd,auditdir,lane,timeout=1500)
            if done['returncode']:raise RuntimeError((auditdir/'stderr.txt').read_text()[-1600:])
            values[branch]=read(auditdir/'report.json')
        assert values['risk']['prefixes']==values['escape']['prefixes']
        assert not values['escape']['score']['immediate']
        record=dict(ok=True,id=c['game'],seed=c['seed'],side=c['side'],exposure=c['exposure'],
            risk=values['risk']['score'],escape=values['escape']['score'],provenance=provenance,
            verifiedMissing={b:v['reconstructed'] for b,v in values.items()},offPath=values['risk']['telemetry'])
        if (prev/'pairs'/c['game']/'paired.json').exists():
            orig=read(prev/'pairs'/c['game']/'paired.json')
            assert all(orig[k]==record[k] for k in orig)
        shared.save(dest/'paired.json',record)
        return record

    def publish(row):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row.get('id'),row.get('error',''),flush=True)

    # First qualify the adjudication on ALL affected previously played branches. No
    # fresh branch may start until every original replay can be verified. Keep the
    # four-thread mask for every split pair; a lane owns only one game at a time.
    per_lane=defaultdict(list);new=[];old_count=0
    for c in sealed:
        prior=prev/'pairs'/c['game']
        started=[b for b in ('risk','escape') if (prior/b).exists()]
        if not started:
            new.append(c);continue
        lanes={tuple(read(prior/b/'worker/command.json')['cpuLane']) for b in started}
        assert len(lanes)==1
        lane=historical.index(list(lanes.pop()));per_lane[lane].append(c)
        for b in started:
            origin=prior/b
            assert (origin/'replay.json.gz').is_file()
            if not (origin/'score.json').exists():
                stderr=(origin/'worker/stderr.txt').read_text()
                assert 'assert len(ts)>=minimum and len(prior)>=prefix_n' in stderr and 'AssertionError' in stderr
                before=out/'preflight'/(c['game']+'-'+b)
                cmd=[sys.executable,'-Bu',__file__,path,'--audit',origin,before/'reconstructed.json']
                done=shared.bounded.run_logged(cmd,before,lane,timeout=1500)
                assert done['returncode']==0,(before/'stderr.txt').read_text()
                assert read(before/'reconstructed.json')['reconstructed']
            old_count+=1
    assert old_count==p['existingBranches']
    shared.save(out/'preflight.json',dict(preserved=old_count,unplayed=108-old_count))
    def lane_batch(lane):
        return [adjudicate(c,lane) for c in per_lane[lane]]
    records=[]
    # Audit already played branches and finish split pairs before admitting whole fresh pairs.
    with ThreadPoolExecutor(max_workers=len(historical)) as pool:
        for result in pool.map(lane_batch, sorted(per_lane)):
            for row in result:publish(row);records.append(row)
    random.Random(p['seedStart']).shuffle(new)
    extra=shared.schedule(new,historical,adjudicate,publish)
    assert len(extra)==len(new) and all(r['ok'] for r in extra)
    records.extend(extra)
    assert len(records)==54 and len({r['id'] for r in records})==54
    groups={'all':records,'higherExposure':[r for r in records if r['exposure']>=.1],'lowerExposure':[r for r in records if r['exposure']<.1]}
    summary={k:original.paired_stats(v) for k,v in groups.items() if v}
    h=summary['higherExposure']
    summary['testConditionalPolicy']=bool(h['cases']>=12 and h['gain']>=.1 and h['paired95'][0]>0 and summary['all']['forfeits']==0)
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==2:run(path)
    elif sys.argv[2]=='--play':play_once(read(path),Path(sys.argv[3]))
    elif sys.argv[2]=='--audit':
        job=Path(sys.argv[3]);report=audit(read(path),read(job/'case.json'),job)
        shared.save(Path(sys.argv[4]),report)
    else:raise ValueError(sys.argv[2])
