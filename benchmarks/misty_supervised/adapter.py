"""Opt-in supervised Misty with charged private-history preparation and no pondering."""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.transport import Supervisor,owned_processes

def main():
    opt=argparse.ArgumentParser(add_help=False);opt.add_argument('--supervised',action='store_true')
    flag,rest=opt.parse_known_args()
    if not flag.supervised:
        os.execv(sys.executable,[sys.executable,str(ROOT/'benchmarks/misty_coalesced_kluss/adapter.py'),*rest])
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,required=True);p.add_argument('--stockfish',required=True)
    p.add_argument('--metrics',type=Path,required=True);a=p.parse_args(rest)
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(a.stockfish)
    import fow_bounded as runtime
    from benchmarks.misty_bridge.adapter import PrivateHistory
    if sys.stdin.readline().strip()!='fow':raise ValueError('expected fow')
    color,base,increment=sys.stdin.readline().split();increment=float(increment)
    if color not in ('w','b'):raise ValueError('invalid side')
    h=PrivateHistory(color=='w');pending=[];last_states=None
    sup=Supervisor([sys.executable,ROOT/'benchmarks/misty_supervised/worker.py','--stockfish',a.stockfish,
                    '--side','white' if color=='w' else 'black','--seed',a.seed])
    def terminate(signum,frame):
        sup.close();raise SystemExit(128+signum)
    signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
    try:
        a.metrics.parent.mkdir(parents=True,exist_ok=True)
        with a.metrics.open('x') as metrics:
            print('ready',flush=True)
            for line in sys.stdin:
                text=line.strip()
                if len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                    pending.append(text);continue
                start=time.monotonic();clock=float(text);allowance=runtime.budget(clock,increment)
                if last_states is not None:
                    current=owned_processes(sup.process.pid)
                    if current.keys()!=last_states.keys():raise RuntimeError('Stopped process tree changed between turns')
                    for pid,old in last_states.items():
                        if current[pid]['state'] not in ('T','t','Z') or current[pid]['cpuTicks']!=old['cpuTicks']:
                            raise RuntimeError('Off-turn worker CPU detected')
                for obs in pending:h.accept(obs)
                legal=[m.uci() for m in h.legal_moves()]
                move,row=sup.play(pending,clock,increment,legal,h.ply,max(0.,allowance-(time.monotonic()-start)))
                pending.clear();last_states=row['stoppedProcesses']
                row['inputClockSeconds']=clock;row['budgetSeconds']=allowance
                row['decisionSeconds']=time.monotonic()-start;row['offTurnCpuTicks']=0
                row['totalVirtualBytes']=sum(s['virtualBytes'] for s in last_states.values())+int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE')
                if row['totalVirtualBytes']>=6*1024**3:raise RuntimeError('Supervised tree exceeds6GiB VAS')
                metrics.write(json.dumps(row)+'\n');metrics.flush()
                print('move '+move,flush=True)
    finally:sup.close()

if __name__=='__main__':main()
