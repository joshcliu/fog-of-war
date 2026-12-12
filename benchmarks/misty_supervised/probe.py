"""Read-only private-history exercise of the supervised controller."""
import argparse
import json
import os
import signal
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.transport import Supervisor,owned_processes
from benchmarks.misty_supervised.validate import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--stockfish',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    case=json.loads(a.case.read_text());expected=validate(case);a.output.mkdir(parents=True,exist_ok=False)
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(a.stockfish)
    import fow_bounded as runtime
    from benchmarks.misty_bridge.adapter import PrivateHistory
    h=PrivateHistory(case['side']=='white');pending=[];rows=[]
    sup=Supervisor([sys.executable,ROOT/'benchmarks/misty_supervised/worker.py','--stockfish',a.stockfish,
                    '--side',case['side'],'--seed',a.seed])
    def terminate(signum,frame):
        sup.close();raise SystemExit(128+signum)
    signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
    try:
        with (a.output/'decisions.jsonl').open('x') as out:
            for event in case['events']:
                if event['kind']=='own':sup.previous_move=event['ownMove']
                h.accept(event['observation']);pending.append(event['observation'])
                if 'clock' not in event:continue
                legal=[m.uci() for m in h.legal_moves()]
                move,row=sup.play(pending,event['clock'],case['increment'],legal,h.ply,runtime.budget(event['clock'],case['increment']))
                pending.clear();assert move in legal
                before=owned_processes(sup.process.pid);time.sleep(.02);after=owned_processes(sup.process.pid)
                assert before.keys()==after.keys()
                for pid in before:
                    assert before[pid]['cpuTicks']==after[pid]['cpuTicks'],'Off-turn CPU work'
                    assert after[pid]['state'] in ('T','t','Z'),'Worker not stopped'
                row['offTurnCpuTicks']=0
                row['totalVirtualBytes']=sum(v['virtualBytes'] for v in after.values())+int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE')
                assert row['totalVirtualBytes']<6*1024**3,'Supervised tree exceeds memory bound'
                assert row['decisionSeconds']<=row['budgetSeconds']+.1,'Supervisor missed deadline'
                rows.append(row);out.write(json.dumps(row)+'\n');out.flush()
        assert len(rows)==expected
        summary=dict(decisions=len(rows),emergencies=sum(r['source']=='emergency' for r in rows),
            supervisorCheckpoints=sum(r['source']=='supervisor_checkpoint' for r in rows),
            complete=sum(r['workerComplete'] for r in rows),offTurnCpuTicks=0,
            maxOverrun=max(r['decisionSeconds']-r['budgetSeconds'] for r in rows),strengthEvidence=False)
        (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    finally:sup.close()

if __name__=='__main__':main()
