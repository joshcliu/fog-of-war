"""Paired private-history latency diagnostic; frozen decisions and recorded actions."""
import argparse
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_thp.launch import state
from benchmarks.misty_native_timing_v3.trace import sample,delta
from benchmarks.misty_startup_trace_v2.probe import install_trace,process_snapshot
from benchmarks.run_host_latency_snapshot import snapshot

def memory(pid):
    out=dict(pid=pid)
    for name in ('status','smaps_rollup'):
        try:
            text=(Path('/proc')/str(pid)/name).read_text()
            out[name]=[l for l in text.splitlines() if l.startswith(('THP_enabled:','AnonHugePages:','Rss:','Pss:','VmSize:','VmRSS:'))]
        except OSError as e:out[name]=type(e).__name__
    out.update(process_snapshot(pid));return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--stockfish',required=True);p.add_argument('--mode',choices=['default','off'],required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    assert state()==(a.mode=='off'),'THP policy did not survive exec'
    from benchmarks.misty_deadline_contract.adapter import configure,Controller
    configure(a.stockfish)
    import chess
    import fow_bounded as runtime
    from fow_chess.cfr.leaf_eval_stockfish import _FaithfulUCIClient
    runtime.ENABLE_COALESCED_KLUSS=True
    case=json.loads(a.case.read_text());c=None;events=[];processes=[];rows=[]
    originals=[(runtime.DeadlineReader,n,getattr(runtime.DeadlineReader,n)) for n in ('__init__','__next__','_expire')]
    originals.append((_FaithfulUCIClient,'_send',_FaithfulUCIClient._send))
    event=install_trace(runtime,_FaithfulUCIClient,events,processes)
    original_expire=runtime.DeadlineReader._expire
    def expire(reader):
        event('owned_child_before_timeout',memory=memory(reader.process.pid))
        return original_expire(reader)
    runtime.DeadlineReader._expire=expire
    before=sample();host_before=snapshot();startup_error=None
    try:
        try:c=Controller(case['side']=='white',a.seed,lambda name:event('stage',name=name))
        except runtime.BudgetExpired as e:startup_error=repr(e)
        finally:
            startup_resources=delta(before,sample())
            for owner,name,fn in originals:setattr(owner,name,fn)
        startup=dict(mode=a.mode,seed=a.seed,error=startup_error,resources=startup_resources,events=events,
            ownMemory=memory(__import__('os').getpid()),children=[memory(p.pid) for p in processes])
        (a.output/'startup.json').write_text(json.dumps(startup,indent=2)+'\n')
        if c is not None:
            pending=[]
            with (a.output/'decisions.jsonl').open('x') as out:
                for event in case['events']:
                    if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                    pending.append(event['observation'])
                    if 'clock' not in event:continue
                    before=sample();move,row=c.play(pending,event['clock'],case['increment']);pending.clear()
                    row['resources']=delta(before,sample())
                    assert move in c.history.legal_moves()
                    row['ownMemory']=memory(__import__('os').getpid())
                    row['engineMemory']=memory(c.strategy._engine._stockfish._engine.p.pid)
                    assert row['virtualBytes']<6*1024**3,'Memory limit'
                    out.write(json.dumps(row)+'\n');out.flush();rows.append(row)
        summary=dict(mode=a.mode,seed=a.seed,startupError=startup_error,startupResources=startup_resources,
            decisions=len(rows),overshoots=[r['ply'] for r in rows if r['decisionSeconds']>r['budgetSeconds']+.1],
            maxExcessSeconds=max([r['decisionSeconds']-r['budgetSeconds'] for r in rows],default=0),
            maxSystemSeconds=max([r['resources']['systemCpu'] for r in rows],default=0),
            emergencies=sum(r['source']=='emergency' for r in rows),strengthEvidence=False)
        (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        (a.output/'host.json').write_text(json.dumps(dict(before=host_before,after=snapshot()),indent=2)+'\n')
    finally:
        if c is not None:c.close()
        for child in processes:
            if child.poll() is None:child.kill()
            child.wait(timeout=2)

if __name__=='__main__':main()
