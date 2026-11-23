"""Linux per-bot snapshots and preservation of the supervisor's own paused workers."""
import os
from pathlib import Path
import signal
import time

from benchmarks.misty_rules_baselines.turn_isolation import GroupControl
from scripts.learning.process_tree import process_tree

TICKS=os.sysconf("SC_CLK_TCK")
PAGE=os.sysconf("SC_PAGE_SIZE")


def snapshot(proc):
    _,owned=process_tree(proc.pid)
    rows=[]
    for pid in sorted(owned):
        try:
            data=(Path("/proc")/str(pid)/"stat").read_text().rsplit(")",1)[1].split()
        except (FileNotFoundError,ProcessLookupError):
            continue
        assert int(data[2])==proc.pid,"bot descendant left its group"
        rows.append(dict(pid=pid,parent=int(data[1]),group=int(data[2]),state=data[0],
                         cpuSeconds=(int(data[11])+int(data[12]))/TICKS,rssBytes=int(data[21])*PAGE))
    return rows


class PreserveStops(GroupControl):
    def freeze(self):
        self.stopped={r['pid'] for r in snapshot(self.proc) if r['state'] in ('T','t')}
        super().freeze()

    def resume(self):
        if not self.frozen or not self.stopped:
            return super().resume()
        # The bot paused these children itself before publishing its move.
        for row in sorted(snapshot(self.proc),key=lambda r:r['pid']==self.proc.pid):
            if row['pid'] not in self.stopped:
                try:os.kill(row['pid'],signal.SIGCONT)
                except ProcessLookupError:pass
        self.frozen=False
        self.events.append(dict(operation="resume",side=self.side,at=time.monotonic(),keptStopped=sorted(self.stopped)))


def contract():
    import subprocess
    import sys
    program="""import os,signal,subprocess,sys
child=subprocess.Popen([sys.executable,'-c','import signal;signal.pause()'])
os.kill(child.pid,signal.SIGSTOP)
os.waitpid(child.pid,os.WUNTRACED)
print(child.pid,flush=True)
sys.stdin.readline()
"""
    bot=subprocess.Popen([sys.executable,"-c",program],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                         text=True,start_new_session=True)
    try:
        child=int(bot.stdout.readline())
        events=[];control=PreserveStops(bot,"fixture",events)
        control.freeze();control.resume()
        rows={r["pid"]:r for r in snapshot(bot)}
        assert rows[child]["state"]=="T" and rows[bot.pid]["state"]!="T"
        return dict(verifiedStoppedChild=True,ownedProcesses=len(rows))
    finally:
        os.killpg(bot.pid,signal.SIGKILL);bot.wait()
        bot.stdout.close();bot.stdin.close()
