"""Move a live clock trial to idle lanes on both NUMA nodes, without replaying a slot."""
from collections import deque
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

CAP = Path(__file__).resolve().parent
ROOT = CAP.parent
sys.path.insert(0, str(ROOT))
import run as trial
from trap_study import runner as host
from field import lease


def read(path):
    return json.loads(path.read_text())


def stat(pid):
    return (Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()


def key(row):
    return row['panel'], row['arm'], row['pair'], row['color']


def paths(item):
    op,arm,p,color=item
    name=f'{arm}-{p:03d}-{color}'
    base=ROOT/'field'/op
    return base/'logs'/(name+'.log'), base/'games'/(name+'.row.json')


def checked_inputs():
    if trial.HERE!=ROOT or (ROOT/'decision.json').exists() or any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Wrong directory, finished study, or inherited player flags')
    for name,digest in read(ROOT/'inputs.json').items():
        if trial.digest(ROOT/name)!=digest:raise ValueError(('Changed study input',name))
    if read(ROOT/'safety.json')!={'passed':True,'games':12}:raise ValueError('Missing safety result')
    for op in trial.NAMES:trial.DEFAULTS[op]=trial.defaults(trial.opponent_path(op))


def parent_check(pid, birth):
    parent=Path('/proc')/str(pid)
    if ((parent/'cwd').resolve()!=ROOT or stat(pid)[19]!=birth or
            (parent/'cmdline').read_bytes().split(bytes([0]))[-2]!=b'run.py'):
        raise ValueError('Parent identity changed')
    return parent


def snapshot(pid,birth,fd,order):
    """Freeze only a sleeping dispatcher at a verified, recoverable polling boundary."""
    parent=parent_check(pid,birth)
    logs={paths(item)[0]:item for item in order}
    until=time.monotonic()+75
    while time.monotonic()<until:
        if (parent/'wchan').read_text().strip() not in ('do_select','hrtimer_nanosleep','__x64_sys_select','do_sys_poll'):
            time.sleep(.1)
            continue
        signal.pidfd_send_signal(fd,signal.SIGSTOP)
        accepted=False
        try:
            for _ in range(100):
                if stat(pid)[0]=='T':break
                time.sleep(.01)
            if stat(pid)[0]!='T':raise ValueError('Could not pause dispatch')
            state=read(ROOT/'progress.json')
            if state['stage']!='field' or state['errors'] or (ROOT/'error.json').exists():
                raise ValueError(('Original controller state',state))
            children=list(map(int,(parent/'task'/str(pid)/'children').read_text().split()))
            field=ROOT/'field'
            rows=[json.loads(l) for l in (field/'verified.jsonl').read_text().splitlines()]
            done={key(r) for r in rows}
            started={logs[p] for p in field.glob('*/logs/*.log')}
            if len(done)!=len(rows) or not done<=started:raise ValueError('Inconsistent ledger')
            if (len(rows)!=state['completed'] or len(children)!=state['active'] or
                    len(started)!=len(rows)+len(children) or len(order)-len(started)!=state['queued']):
                continue
            if started!=set(order[:len(started)]):raise ValueError('Logs are not original schedule prefix')
            for child in children:
                if stat(child)[0]!='Z':
                    args=(Path('/proc')/str(child)/'cmdline').read_bytes().split(bytes([0]))
                    if b'game' not in args or not any(str(ROOT/'runners').encode() in arg for arg in args):
                        raise ValueError(('Unexpected child',child))
            snap=dict(pid=pid,startTicks=birth,children=children,prior=state,
                      logs=len(started),verifiedBefore=len(rows),inFlight=sorted(started-done),
                      ledgerSHA256=trial.digest(field/'verified.jsonl'))
            trial.write(CAP/'handoff.json',snap)
            accepted=True
            return rows,started,children
        finally:
            if not accepted:
                signal.pidfd_send_signal(fd,signal.SIGCONT)
                time.sleep(.2)
    raise ValueError('No consistent polling boundary; original dispatcher remains live')


def available(limit,owned):
    used=set(owned)|trial.reserved()
    allowed=os.sched_getaffinity(0)-used
    free_kib=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
    limit=min(limit,max(0,(free_kib-16*1024**2)//(2*1024**2)))
    slots=[]
    for node in sorted(Path('/sys/devices/system/node').glob('node[0-9]*')):
        mask=allowed.intersection(host.parse_cpu_list((node/'cpulist').read_text()))
        if len(mask)<4 or len(slots)>=limit:continue
        candidates,_=host.pick_lanes(limit-len(slots),sample=2,busy_limit=.36,allowed=','.join(map(str,sorted(mask))))
        for lane in candidates:
            handles=lease(lane)
            if handles:slots.append((lane,handles))
    return slots


def append_checked(rows,seen,item,lane):
    if item in seen:raise ValueError(('Repeated result',item))
    row=trial.validate('field',item,trial.PLAN['panels'],lane)
    with (ROOT/'field/verified.jsonl').open('a') as f:
        print(json.dumps(row),file=f)
    rows.append(row)
    seen.add(item)


def main():
    lock=(CAP/'ownership.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with (CAP/'started.json').open('x') as f:json.dump({'pid':os.getpid(),'time':time.time()},f)
    checked_inputs()
    amend=read(CAP/'amendment.json')
    pid=amend['originalPid']
    if pid!=read(ROOT/'started.json')['pid']:raise ValueError('Wrong dispatcher')
    birth=amend['originalStartTicks']
    fd=os.pidfd_open(pid)
    specs=trial.PLAN['panels']
    order=list(trial.schedule(specs))
    rows,started,children=snapshot(pid,birth,fd,order)
    seen={key(r) for r in rows}
    inherited=started-seen
    pending=deque(i for i in order if i not in started)
    old_lanes=read(CAP/'handoff.json')['prior']['lanes']
    max_lanes=min(64,len(os.sched_getaffinity(0))//4)
    leases,active,errors=[],{},[]
    next_acquire=0
    while pending or active or children:
        if children and all(stat(c)[0]=='Z' for c in children):
            # The old parent owns the wait status. Leave it paused until every child has returned.
            exit_codes=[(c,stat(c)[49]) for c in children if int(stat(c)[49])!=0]
            if exit_codes:errors.append(dict(legacyExits=exit_codes))
            for item in sorted(inherited):
                try:
                    _,path=paths(item)
                    lane=tuple(map(int,read(path)['cpus'].split(',')))
                    if list(lane) not in old_lanes:raise ValueError(('Unregistered original lane',lane))
                    append_checked(rows,seen,item,lane)
                except Exception as exc:errors.append(dict(item=item,error=repr(exc)))
            parent_check(pid,birth)
            signal.pidfd_send_signal(fd,signal.SIGTERM)
            signal.pidfd_send_signal(fd,signal.SIGCONT)
            import select
            pol=select.poll();pol.register(fd,select.POLLIN)
            if not pol.poll(5000):raise RuntimeError('Original dispatcher did not exit')
            if {paths(i)[0] for i in order if i in started}!=set((ROOT/'field').glob('*/logs/*.log')):
                raise RuntimeError('Unexpected dispatch during handoff')
            os.close(fd)
            children=[]
            trial.write(CAP/'drained.json',dict(games=len(inherited),exits=exit_codes,errors=errors,at=time.time()))
            next_acquire=0
        for ix,(proc,item) in list(active.items()):
            if proc.poll() is None:continue
            del active[ix]
            try:
                if proc.returncode:raise ValueError(('Worker exit',proc.returncode))
                append_checked(rows,seen,item,leases[ix][0])
            except Exception as exc:errors.append(dict(item=item,error=repr(exc)))
        if errors:pending.clear()
        # The inherited lanes remain exclusively leased until their parent exits.
        cap=max_lanes-(len(old_lanes) if children else 0)
        target=min(cap,len(pending)+len(active))
        if pending and len(leases)<target and time.monotonic()>=next_acquire:
            leases.extend(available(target-len(leases),[c for lane,_ in leases for c in lane]))
            next_acquire=time.monotonic()+30
        busy=trial.reserved() if pending and len(active)<len(leases) else set()
        for ix,slot in enumerate(leases):
            if not pending:break
            if ix in active or busy.intersection(slot[0]):continue
            item=pending.popleft()
            if item in started or paths(item)[0].exists() or paths(item)[1].exists():
                errors.append(dict(unexpectedStarted=item));pending.clear();break
            try:proc=trial.launch(slot,'field',item,specs)
            except Exception as exc:
                errors.append(dict(item=item,error=repr(exc)));pending.clear();break
            started.add(item)
            active[ix]=proc,item
        scores={op:{a:trial.tally([r for r in rows if r['panel']==op and r['arm']==a]) for a in s['arms']}
                for op,s in specs.items()}
        legacy_running=sum(stat(c)[0]!='Z' for c in children)
        trial.write(ROOT/'progress.json',dict(stage='field',capacityPid=os.getpid(),completed=len(rows),
                active=len(active)+legacy_running,newActive=len(active),legacyRunning=legacy_running,
                legacyPendingValidation=len(children)-legacy_running,queued=len(pending),cap=max_lanes,
                lanes=[l for l,_ in leases]+(old_lanes if children else []),scores=scores,errors=errors))
        if pending or active or children:time.sleep(5)
    if errors:raise ValueError(errors)
    decision=trial.grade(rows,trial.PLAN)
    trial.write(ROOT/'decision.json',decision)
    trial.write(ROOT/'progress.json',dict(stage='complete',decision=decision['decision'],games=len(rows)))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        trial.write(CAP/'error.json',dict(error=repr(exc)))
        # Before any new slot is launched, a failed handoff can safely give control back.
        receipt=CAP/'handoff.json'
        if receipt.is_file():
            info=read(receipt)
            pid=info['pid']
            if (Path('/proc')/str(pid)).exists() and len(list((ROOT/'field').glob('*/logs/*.log')))==info['logs']:
                parent_check(pid,info['startTicks'])
                if stat(pid)[0]=='T':
                    trial.write(ROOT/'progress.json',info['prior'])
                    os.kill(pid,signal.SIGCONT)
        raise
