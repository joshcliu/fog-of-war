"""Fresh Mac interruption checks; unchanged candidate, no games or Linux claims."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from benchmarks.misty_bridge.install import sha
from benchmarks.misty_descendant_search.macos_diagnostic import save, tree_rss


def probe(args):
    import chess
    from benchmarks.misty_descendant_search.configuration import configure
    configure(args.stockfish, enabled=args.arm=='on')
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_bridge.adapter import decode
    case = json.loads(args.case.read_text())
    controller = Controller(case['side']=='white',args.seed)
    try:
        for event in case['events'][:4]:
            if event['kind']=='own':controller.own=chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic()+10.)
        assert controller.enum.native.finished() and not controller.enum.native.stats()[4]
        assert controller.enum.size>32
        engine = controller.strategy._engine
        legal = controller.history.legal_moves()
        before = dict(rng=repr(engine.rng.getstate()),endpoint=len(controller.enum.events),
            digest=controller.enum.digest,currentWorlds=controller.enum.size,
            privateObservation=controller.history.current)
        reasons, checkpoints = [],[]
        OriginalProxy = runtime.EqProxy

        class ObservedProxy(OriginalProxy):
            def __getattr__(self,name):
                attr = super().__getattr__(name)
                if not callable(attr):return attr
                def call(*a,**kw):
                    try:return attr(*a,**kw)
                    except runtime.BudgetExpired as error:
                        reasons.append(dict(method=name,reason=str(error)))
                        raise
                return call

        runtime.EqProxy = ObservedProxy
        original_checkpoint = runtime.checkpoint
        injected = False

        def checkpoint(solution):
            nonlocal injected
            original_checkpoint(solution)
            checkpoints.append(solution.iterations)
            if args.mode=='checkpoint-deadline' and solution.iterations==64:
                assert not injected
                # Emulate expiry immediately AFTER a completed saved policy.
                # Final commit reserve remains; no candidate state is repaired.
                runtime.CURRENT.search_deadline=time.monotonic()-1e-6
                injected=True

        runtime.checkpoint=checkpoint
        _,pieces=decode(controller.history.current)
        start=time.monotonic()
        with runtime.Turn(start+5.,start+4.85,len(controller.enum.events),controller.enum.digest) as turn:
            turn.legal_moves=tuple(legal);turn.enumerator=controller.enum
            turn.perspective=controller.side
            turn.private_king=next(s for s,p in pieces.items() if p==chess.Piece(chess.KING,controller.side))
            commit_interrupted=False
            try:
                move=engine.choose_move(iterations=4096,time_budget_seconds=None,i_sample_size=32,
                    max_actions=controller.strategy._max_actions,kluss_k=controller.strategy._kluss_k,
                    use_rust_tree=True,legal_moves=legal)
            except runtime.BudgetExpired as error:
                reasons.append(dict(method='commit',reason=str(error)))
                move=runtime.retained_move();commit_interrupted=True
            move=runtime.finish_king_guard(move)
            sol=engine.last_solution
            assert move in legal and sol is not None and sol.iterations>0
            assert sol.total_tree_nodes<=8192 and time.monotonic()-start<5.1
            assert all(g['completed'] or g['input']==g['output'] for g in turn.guards)
            policy={m.uci():p for m,p in sol.strategy_at_root.items()}
            assert policy and all(math.isfinite(v) and v>=0 for v in policy.values())
            assert abs(sum(policy.values())-1.)<1e-6
            assert turn.completed_move is not None
            saved=runtime.retained_move()
            assert saved==move and saved in legal and turn.completed_move.snapshot==controller.enum.snapshot
            if args.mode=='checkpoint-deadline':
                assert injected and turn.interrupted and sol.iterations==64
                assert any(r['reason'].startswith('whole-turn search deadline') for r in reasons)
            else:
                assert not injected
            if turn.interrupted:
                assert turn.solution is not None and sol.iterations==checkpoints[-1]
            print(json.dumps(dict(passed=True,arm=args.arm,mode=args.mode,seed=args.seed,before=before,
                roots=engine.last_root_fens,move=move.uci(),retainedMove=saved.uci(),
                legalMoves=[m.uci() for m in legal],iterations=sol.iterations,treeNodes=sol.total_tree_nodes,
                policy=policy,checkpoints=checkpoints,interrupted=turn.interrupted,injected=injected,
                reasons=reasons,guards=turn.guards,kingGuard=turn.king_guard,
                commitInterrupted=commit_interrupted,
                commitStage=turn.completed_move.stage,seconds=time.monotonic()-start,
                strengthEvidence=False,linuxPreflightPassed=False)),flush=True)
    finally:controller.close()


def study(args):
    plan=json.loads(args.plan.read_text());assert plan['status']=='registered'
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',attempts=[],groups=[],games=0,strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for name,digest in plan['expectedFilesSha256'].items():assert sha(ROOT/name)==digest,name
        for name,digest in manifest['nativeModuleHashes'].items():assert sha(Path(name))==digest
        assert sha(Path(manifest['stockfish']))==manifest['stockfishSha256']
        for name,digest in source['expectedFilesSha256'].items():assert sha(ROOT/plan['source']/name)==digest
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            source=json.loads((ROOT/plan['sourceParity']).read_text())
            assert json.loads((ROOT/plan['mechanismGate']).read_text())['passed']
            verify();save(out/'protocol.json',plan)
            end=time.monotonic()+plan['wallSeconds']
            for mode in plan['modes']:
                for i,seed in enumerate(plan['seeds'][mode]):
                    rows={}
                    for arm in (['parent','on'] if i==0 else ['on','parent']):
                        verify()
                        label=f'{mode}-{seed}-{arm}';folder=out/label;folder.mkdir()
                        command=[manifest['pythonPath'],str(Path(__file__).resolve()),'--probe',
                            '--mode',mode,'--arm',arm,'--seed',str(seed),'--case',str(ROOT/plan['case']),
                            '--stockfish',manifest['stockfish']]
                        save(folder/'command.json',dict(command=command,nice=10))
                        attempt=dict(label=label,status='running');progress['attempts'].append(attempt)
                        checkpoint(status='running',active=label)
                        start=time.monotonic();peak=0;error=None
                        with (folder/'stdout.txt').open('w') as stdout,(folder/'stderr.txt').open('w') as stderr:
                            child=subprocess.Popen(['nice','-n','10',*command],cwd=ROOT,
                                stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(slot,))
                            try:
                                while child.poll() is None:
                                    peak=max(peak,tree_rss(child.pid))
                                    if peak>6*1024**3:raise RuntimeError('Local RSS gate')
                                    if time.monotonic()>min(end,start+30):raise TimeoutError('Local wall gate')
                                    time.sleep(.25)
                            except BaseException as exc:
                                error=repr(exc)
                                if child.poll() is None:
                                    os.killpg(child.pid,signal.SIGTERM)
                                    try:child.wait(timeout=5)
                                    except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                            rc=child.wait()
                        execution=dict(returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak)
                        save(folder/'execution.json',execution)
                        attempt.update(status='completed' if rc==0 and error is None else 'failed',**execution)
                        checkpoint(active=None)
                        assert rc==0 and error is None,'Preserved failed stress process'
                        row=json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1])
                        assert row['passed'] and row['arm']==arm and row['mode']==mode
                        rows[arm]=row
                    assert rows['parent']['before']==rows['on']['before']
                    assert rows['parent']['roots']==rows['on']['roots']
                    progress['groups'].append(dict(mode=mode,seed=seed,inputsMatched=True,
                        parentIterations=rows['parent']['iterations'],candidateIterations=rows['on']['iterations'],
                        parentReasons=rows['parent']['reasons'],candidateReasons=rows['on']['reasons']))
                    checkpoint()
            verify();assert len(progress['attempts'])==8
            assert any(g['mode']=='capacity' and any(r['reason']=='bounded tree capacity'
                for r in g['candidateReasons']) for g in progress['groups']), 'Candidate capacity recovery not exercised'
            save(out/'gate.json',dict(passed=True,processes=8,groups=progress['groups'],
                protocolSha256=sha(args.plan),strengthEvidence=False,linuxPreflightPassed=False,gamesAuthorized=False))
            checkpoint(status='complete; local interruption evidence only',active=None)
    except BaseException as error:
        checkpoint(status='stopped; preserve and review',error=repr(error),active=None)
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path)
    p.add_argument('--probe',action='store_true')
    p.add_argument('--mode',choices=('capacity','checkpoint-deadline'))
    p.add_argument('--arm',choices=('parent','on'))
    p.add_argument('--seed',type=int)
    p.add_argument('--case',type=Path)
    p.add_argument('--stockfish')
    a=p.parse_args()
    if a.probe:probe(a)
    else:study(a)
