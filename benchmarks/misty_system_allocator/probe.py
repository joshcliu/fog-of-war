"""Fresh private-history validity check; no supervisor or injected latency."""
import argparse
import json
from pathlib import Path
import resource
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.validate import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--stockfish',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    case=json.loads(a.case.read_text());expected=validate(case);a.output.mkdir(parents=True,exist_ok=False)
    from benchmarks.misty_deadline_contract.adapter import configure,Controller
    configure(a.stockfish)
    import chess,fow_rust,fow_bounded as runtime
    assert fow_rust.research_allocator()=='system'
    runtime.ENABLE_COALESCED_KLUSS=True
    c=Controller(case['side']=='white',a.seed);pending=[];rows=[]
    try:
        with (a.output/'decisions.jsonl').open('x') as out:
            for event in case['events']:
                if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:continue
                before=resource.getrusage(resource.RUSAGE_SELF)
                move,row=c.play(pending,event['clock'],case['increment']);pending.clear()
                after=resource.getrusage(resource.RUSAGE_SELF)
                row['systemCpu']=after.ru_stime-before.ru_stime;row['userCpu']=after.ru_utime-before.ru_utime
                rows.append(row);out.write(json.dumps(row)+'\n');out.flush()
                assert move in c.history.legal_moves()
                assert row['virtualBytes']<6*1024**3
                assert row['decisionSeconds']<=row['budgetSeconds']+.1,'Internal deadline overrun'
        assert len(rows)==expected
        summary=dict(decisions=len(rows),emergencies=sum(r['source']=='emergency' for r in rows),
            maxOverrun=max(r['decisionSeconds']-r['budgetSeconds'] for r in rows),
            maxSystemCpu=max(r['systemCpu'] for r in rows),totalSystemCpu=sum(r['systemCpu'] for r in rows),
            maxVirtualBytes=max(r['virtualBytes'] for r in rows),strengthEvidence=False)
        (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    finally:c.close()

if __name__=='__main__':main()
