"""Private actor subprocess ownership, transport and startup admission."""
import json
from pathlib import Path
import selectors
import subprocess

ROOT=Path(__file__).resolve().parents[2]
from benchmarks.private_checkpoint.study import save
from benchmarks.continual_search.startup_admission import startup_slot

class Actor:
    def __init__(self,plan,case,folder,record=True):
        self.proc=None;self.folder=folder;folder.mkdir(exist_ok=False)
        self.log=(folder/'private-rpc.jsonl').open('x');self.err=(folder/'stderr.txt').open('x')
        self.selector=selectors.DefaultSelector()
        command=[str((ROOT/plan['python']).resolve()),'-I','-S','-B',str(ROOT/'benchmarks/action_value/capacity_actor.py'),
            '--payload',str(ROOT/plan['payload']),'--source',str(ROOT/plan['nativeBuild']/'candidate/source/src'),
            '--native',str(ROOT/plan['nativeBuild']/'candidate/native'),'--seed',str(case['seed'])]
        if record:command+=['--record']
        save(folder/'command.json',command)
        try:
            with startup_slot(ROOT/plan['output']/'startup-slots',2,folder/'startup.jsonl',folder.name,300):
                self.proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,
                    text=True,bufsize=1,cwd=folder)
                self.selector.register(self.proc.stdout,selectors.EVENT_READ)
                self.send(dict(side=case['side']));ready=self.read(15.)
                assert ready==dict(ready=True,pid=self.proc.pid)
        except BaseException:self.close();raise
    def send(self,value):
        self.log.write(json.dumps(dict(direction='input',value=value))+'\n');self.log.flush()
        self.proc.stdin.write(json.dumps(value)+'\n');self.proc.stdin.flush()
    def read(self,seconds):
        assert self.selector.select(seconds),'Actor response timeout'
        line=self.proc.stdout.readline();assert line,'Actor exited: '+str(self.proc.poll())
        value=json.loads(line);self.log.write(json.dumps(dict(direction='output',value=value))+'\n');self.log.flush();return value
    def call(self,value,seconds=150.):self.send(value);return self.read(seconds)
    def close(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try:self.call(dict(op='close'),10.);self.proc.wait(timeout=10.)
                except BaseException:self.proc.kill();self.proc.wait()
            save(self.folder/'exit.json',dict(returncode=self.proc.returncode))
        self.selector.close();self.log.close();self.err.close()
