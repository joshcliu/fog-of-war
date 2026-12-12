"""Replay one failed private RPC stream; never resume or replace the failed corpus."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit import save
from benchmarks.action_value.audit_evidence import read,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from scripts.learning.process_tree import process_tree

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args();plan=read(a.plan)
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']};before={n:sha(ROOT/n) for n in pins};assert before==pins
        save(out/'inputs-before.json',before)
        corpus=ROOT/plan['failedCorpus'];assert read(corpus/'terminal.json')['failed']
        assert read(corpus/plan['sourceFolder']/'attempt.json')['returncode']==1
        source=corpus/plan['sourceFolder']/plan['side'];rows=[json.loads(x) for x in (source/'private-rpc.jsonl').read_text().splitlines()]
        assert len(rows)%2==1 and rows[-1]['direction']=='input' and rows[-1]['value']['op']=='play'
        command=read(source/'command.json');assert command[4]==str(ROOT/'benchmarks/stateful_actions/actor.py')
        command[4]=str(ROOT/'benchmarks/action_value/observed_actor_reason.py')
        hw=hardware(plan['resources'],1);save(out/'hardware.json',hw);lane=hw['lanes'][0]
        command=['taskset','-c',','.join(map(str,lane)),*command]
        folder=out/'actor';folder.mkdir();save(folder/'command.json',command)
        selector=selectors.DefaultSelector();started=time.monotonic();peak=0;failed=True;child=None;compared=[];last_reply=None
        try:
            with (folder/'stderr.txt').open('x') as stderr,(folder/'private-rpc.jsonl').open('x') as transcript:
                child=subprocess.Popen(command,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,
                    text=True,bufsize=1,pass_fds=(fd,),start_new_session=True)
                selector.register(child.stdout,selectors.EVENT_READ)
                def send(q):
                    transcript.write(json.dumps(dict(direction='input',value=q))+'\n');transcript.flush()
                    child.stdin.write(json.dumps(q)+'\n');child.stdin.flush()
                def receive(seconds):
                    nonlocal peak
                    deadline=time.monotonic()+seconds
                    while time.monotonic()<deadline:
                        rss,_=process_tree(child.pid);peak=max(peak,rss)
                        assert peak<=8*1024**3,'Diagnostic worker RSS exceeded limit'
                        if selector.select(.25):
                            line=child.stdout.readline()
                            if not line:return None
                            v=json.loads(line);transcript.write(json.dumps(dict(direction='output',value=v))+'\n');transcript.flush();return v
                    raise TimeoutError('Diagnostic actor response limit')
                for i in range(0,len(rows)-1,2):
                    q=rows[i];expected=rows[i+1];assert q['direction']=='input' and expected['direction']=='output'
                    send(q['value']);got=receive(150.);assert got is not None,'Actor exited before the previously completed prefix'
                    old=expected['value'];op=q['value'].get('op')
                    if op is None:assert got==dict(ready=True,pid=child.pid)
                    elif op=='play':
                        for field in ('move','fixed','state','uci'):assert got[field]==old[field],(i,field)
                        compared.append(dict(ply=got['state']['ply'],matched=True,move=got['move']))
                    else:assert got==old,(i,op)
                send(rows[-1]['value']);last_reply=receive(150.)
                if last_reply is not None:
                    send(dict(op='close'));assert receive(10.)==dict(closed=True)
                code=child.wait(timeout=10.)
            trace=[json.loads(s) for s in (folder/'diagnostic-play.jsonl').read_text().splitlines()]
            assert trace and len(trace)==len(compared)+1
            final=trace[-1];save(out/'decision-detail.json',final)
            if last_reply is None:assert code!=0
            else:assert code==0 and final['kind']=='return' and final['row']==last_reply['row']
            r=final.get('row',{})
            result=dict(passed=True,matchedPriorSearchDecisions=len(compared),comparisons=compared,
                failedPrivateStream=plan['sourceFolder']+'/'+plan['side'],failureReproduced=last_reply is None,
                observedReturncode=code,kind=final['kind'],error=final.get('error',r.get('error')),
                ply=r.get('ply'),worlds=r.get('currentWorlds'),source=r.get('source'),
                decisionSeconds=r.get('decisionSeconds'),searchInterrupted=r.get('searchInterrupted'),guards=r.get('guards'),
                uci=r.get('uci'),interruptions=final.get('interruptions'),liveTreeSizes=final.get('liveTreeSizes'),treeLimit=final.get('treeLimit'),rawDetailSha256=sha(out/'decision-detail.json'),
                originalCorpusRemainsFailed=True,trainingAdmission=False,strengthEvidence=False)
            save(out/'result.json',result);print(json.dumps(result,indent=2));failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            selector.close()
            if child is not None:
                if child.poll() is None:
                    _,owned=process_tree(child.pid);groups={child.pid}
                    for pid in owned:
                        try:groups.add(os.getpgid(pid))
                        except ProcessLookupError:pass
                    groups.discard(os.getpgrp())
                    for group in groups:
                        try:os.killpg(group,signal.SIGKILL)
                        except ProcessLookupError:pass
                child.wait()
            after={n:sha(ROOT/n) for n in pins};save(out/'inputs-after.json',after)
            save(out/'terminal.json',dict(failed=failed,provenancePassed=after==pins,seconds=time.monotonic()-started,
                completedAt=datetime.now(timezone.utc).isoformat(),peakProcessTreeRssBytes=peak,defaultChanged=False))
            assert after==pins

if __name__=='__main__':main()
