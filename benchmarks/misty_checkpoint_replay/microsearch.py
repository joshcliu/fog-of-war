"""Can certified recovered roots drive a one-second ordinary Misty solve?

Selected mechanism examples, not a controller integration or strength test.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def probe(case,manifest):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'],enabled=True)
    import chess,fow_bounded as runtime
    from benchmarks.misty_resilience.controller import Controller
    from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_resilience.emergency import choose
    witnesses=json.loads((ROOT/case['witnesses']).read_text())
    witness=next(w for w in witnesses if w['arm']=='persistent' and w['ply']==case['ply'])
    wire,own=private_fixture(ROOT/case['replay'],case['color'])
    controller=Controller(case['color']=='white',case['seed'],private_emergency=True,evidence_guard=True)
    try:
        for ply in range(case['ply']+1):
            if ply and (ply%2==1)==controller.side:
                controller.own=chess.Move.from_uci(own[ply-1])
                controller.recent.append(own[ply-1])
            controller.accept([wire[ply]])
        original=controller.enum
        assert original.digest==witness['digest'] and len(original.events)==witness['endpoint']
        # An already validated witness pool replaces pending initialization
        # solely in this cold diagnostic. The prefix certificate is preserved.
        recovered=IdleBudgetEnumerator(controller.side,case['seed'],initial_fens=witness['fens'])
        recovered.events=list(original.events);recovered.digest=original.digest
        controller.enum=recovered;controller.strategy._engine.enumerator=recovered
        budget=runtime.budget
        with patch.object(runtime,'budget',lambda clock,increment:min(1.,budget(clock,increment))):
            move,row=controller.play([],case['clock'],2.)
        assert move in controller.history.legal_moves()
        assert row['source'] in ('search','search_checkpoint')
        assert row['decisionSeconds']<=1.08
        assert row['endpoint']==witness['endpoint'] and row['digest']==witness['digest']
        assert row['roots'] and set(row['roots'])<=set(witness['fens'])
        assert row['virtualBytes'] is None
        print(json.dumps(dict(passed=True,case=case,decision=row,
            originalVisibleEmergency=witness['emergencyMove'],
            recoveredRootsAreSampleNotPosterior=True,strengthEvidence=False)),flush=True)
    finally:controller.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--case-index',type=int);a=p.parse_args()
    plan=json.loads(a.plan.read_text());manifest=json.loads((ROOT/plan['manifest']).read_text())
    if a.case_index is not None:
        probe(plan['cases'][a.case_index],manifest);return
    from benchmarks.compute_slot import compute_slot
    from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    def verify():
        for name,digest in plan['expectedFilesSha256'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
        for name,digest in manifest['nativeModuleHashes'].items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest
        assert hashlib.sha256(Path(manifest['stockfish']).read_bytes()).hexdigest()==manifest['stockfishSha256']
    results=[]
    with compute_slot(plan['id']) as fd:
        verify();(out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
        for i,case in enumerate(plan['cases']):
            verify();folder=out/case['id'];folder.mkdir()
            start=time.monotonic();peak=0;error=None
            cmd=['nice','-n','10',manifest['pythonPath'],str(Path(__file__).resolve()),
                 '--plan',str(a.plan.resolve()),'--case-index',str(i)]
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,
                    start_new_session=True,pass_fds=(fd,))
                try:
                    while child.poll() is None:
                        peak=max(peak,tree_rss(child.pid))
                        if peak>6*1024**3 or time.monotonic()-start>30:raise RuntimeError('Resource limit')
                        time.sleep(.1)
                except BaseException as exc:
                    error=repr(exc)
                    if child.poll() is None:
                        os.killpg(child.pid,signal.SIGKILL);child.wait()
                rc=child.wait()
            attempt=dict(case=case['id'],returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak,command=cmd)
            (folder/'attempt.json').write_text(json.dumps(attempt,indent=2)+'\n')
            assert rc==0 and error is None,'Failed attempt preserved'
            result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
            results.append(result)
        verify();(out/'results.json').write_text(json.dumps(dict(passed=True,cases=results,strengthEvidence=False),indent=2)+'\n')
    print(json.dumps(dict(passed=True,probes=len(results),games=0)))


if __name__=='__main__':main()
