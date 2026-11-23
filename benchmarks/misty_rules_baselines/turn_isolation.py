"""Suspend owned bot process groups between turns, using the referee hook.

This reproduces turn isolation, not gVisor or an arena CPU/memory quota.
"""
import os
import signal
import subprocess
import time


def cpu_seconds(value):
    days = 0
    if '-' in value:
        day, value = value.split('-', 1); days = int(day)
    total = 0.
    for part in value.split(':'):
        total = total*60+float(part)
    return total+days*86400


def owned_snapshot(proc):
    raw = subprocess.check_output(
        ['ps', '-axo', 'pid=,ppid=,pgid=,stat=,time=,rss='], text=True, timeout=2)
    processes = {}
    for line in raw.splitlines():
        pid, ppid, pgid, state, cpu, rss = line.split()
        processes[int(pid)] = dict(pid=int(pid), parent=int(ppid), group=int(pgid),
            state=state, cpuSeconds=cpu_seconds(cpu), rssBytes=int(rss)*1024)
    ids = {proc.pid}
    while True:
        extra = {pid for pid, row in processes.items() if row['parent'] in ids}
        if extra <= ids: break
        ids |= extra
    group = {pid for pid, row in processes.items() if row['group'] == proc.pid}
    assert ids <= group, 'Owned bot descendant escaped its process group'
    return [processes[pid] for pid in sorted(group)]


class GroupControl:
    def __init__(self, proc, side, events):
        self.proc, self.side, self.events = proc, side, events
        self.frozen = False

    def freeze(self):
        from referee import BotFailure
        if self.proc.poll() is not None: raise BotFailure('Bot exited')
        os.killpg(self.proc.pid, signal.SIGSTOP)
        self.frozen = True  # Cleanup must thaw even if the independent check fails.
        until = time.monotonic()+1.
        while True:
            snapshot = owned_snapshot(self.proc)
            if snapshot and all('T' in p['state'] or 'Z' in p['state'] for p in snapshot): break
            if time.monotonic() >= until: raise RuntimeError('Bot group did not stop')
            time.sleep(.002)
        self.events.append(dict(operation='freeze', side=self.side, at=time.monotonic(),
            processes=snapshot, sampledRssBytes=sum(p['rssBytes'] for p in snapshot),
            totalCpuSeconds=sum(p['cpuSeconds'] for p in snapshot)))

    def resume(self):
        if not self.frozen: return
        try: os.killpg(self.proc.pid, signal.SIGCONT)
        except ProcessLookupError: return
        self.frozen = False
        self.events.append(dict(operation='resume', side=self.side, at=time.monotonic()))


def isolated_bot(parent, events):
    class Isolated(parent):
        def _control(self, operation):
            if self.control is None:
                self.control = GroupControl(self.proc, 'white' if self.side else 'black', events)
            return super()._control(operation)
    return Isolated


def contracts():
    assert cpu_seconds('1:02.50') == 62.5
    assert cpu_seconds('01:02:03') == 3723
    assert cpu_seconds('1-01:02:03') == 90123
    return dict(passed=True, cpuParserCases=3)
