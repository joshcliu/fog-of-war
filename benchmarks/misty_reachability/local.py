"""Local diagnostic lifecycle: immutable outputs, source hashes and compute lock."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2)+'\n')


class Job:
    def __init__(self,plan,fd,out):
        self.plan,self.fd,self.out=plan,fd,out
        self.runtime=json.loads((ROOT/plan['manifest']).read_text())
        self.deadline=time.monotonic()+plan['wallSeconds']
        self.state=dict(status='running',attempts=[],strengthEvidence=False)
        self.env=dict(os.environ,RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',CARGO_BUILD_JOBS='2',
            CARGO_NET_OFFLINE='true',RUSTUP_TOOLCHAIN='stable',PYO3_PYTHON=self.runtime['pythonPath'])
        self.record()

    def verify(self):
        for name,digest in self.plan['hashes'].items():assert sha(ROOT/name)==digest,name
        for name,digest in self.runtime['nativeModuleHashes'].items():assert sha(name)==digest,name

    def record(self,**kw):
        self.state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(self.out/'progress.json',self.state)

    def run(self,label,command,timeout,cwd=ROOT):
        self.verify();folder=self.out/label;folder.mkdir()
        cmd=['nice','-n','10',*[str(v) for v in command]]
        entry=dict(id=label,status='running',command=cmd);self.state['attempts'].append(entry);self.record(active=label)
        start=time.monotonic();peak=0;error=None
        with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
            child=subprocess.Popen(cmd,cwd=cwd,env=self.env,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(self.fd,))
            try:
                while child.poll() is None:
                    peak=max(peak,tree_rss(child.pid))
                    if peak>6*1024**3:raise RuntimeError('6 GiB process tree limit')
                    if time.monotonic()>min(self.deadline,start+timeout):raise TimeoutError('wall budget')
                    time.sleep(.2)
            except BaseException as exc:
                error=repr(exc)
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGTERM)
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
            rc=child.wait()
        entry.update(status='completed' if not rc and error is None else 'failed',returncode=rc,error=error,
            seconds=time.monotonic()-start,peakRssBytes=peak);self.record(active=None)
        assert not rc and error is None,'Failed attempt preserved: '+label
        self.verify();return folder


@contextmanager
def locked_job(plan_path):
    plan=json.loads(Path(plan_path).read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    save(out/'protocol.json',plan);save(out/'progress.json',dict(status='waiting for compute slot'))
    with compute_slot(plan['id']) as fd:
        job=Job(plan,fd,out)
        try:
            job.verify()
            for name in plan['hashes']:
                if name.startswith('benchmarks/'):
                    dest=out/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            yield job
            job.verify();job.record(status='completed')
        except BaseException as exc:
            job.record(status='failed; preserve evidence',error=repr(exc));raise
