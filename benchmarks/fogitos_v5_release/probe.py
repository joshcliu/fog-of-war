"""New release parity against the previously tested shortcut source route."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time


def main():
    p=argparse.ArgumentParser()
    for name in ('root','site','build','stockfish','case','correctness-plan','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--package',action='store_true')
    a=p.parse_args()
    assert sys.flags.isolated and sys.flags.no_site and sys.platform=='linux'
    root=a.root.resolve(); build=a.build.resolve()
    os.chdir('/tmp')
    sys.path[:0]=[str(root),str(a.site.resolve())]
    # This module imports no engine until main; the actual wrapper will install
    # the tested native/source paths and configure the two flags AFTER the reset.
    from benchmarks.misty_idle_budget import adapter
    completed=[]
    def fixed_main():
        import chess
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(a.stockfish.resolve(),enabled=True)
        assert os.environ.get('FOW_EQ_SEED_ONCE')=='1'
        assert os.environ.get('FOW_EQ_CF_REACH')=='1'
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        import fow_rust.fow_rust as native
        import fow_chess.cfr.gt_cfr as solver
        assert Path(native.__file__).resolve().is_relative_to(build/'native')
        assert Path(solver.__file__).resolve().is_relative_to(build/'source/src')
        # These are the already recorded private regression roots, not referee truth.
        case=json.loads(a.case.read_text());assert case['privateInputsOnly'] and case['color']=='black'
        c=Controller(False,a.seed)
        try:
            for ply,text in enumerate(case['observations']):
                if str(ply-1) in case['ownMoves']:
                    c.own=chess.Move.from_uci(case['ownMoves'][str(ply-1)])
                c.accept([text])
            assert c.enum.digest==case['originSnapshot']['digest']
            c.enum=IdleBudgetEnumerator(False,a.seed,initial_fens=case['roots'])
            c.strategy._engine.enumerator=c.enum
            c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size==len(case['roots'])
            move,row=c.play([],180.,2.,fixed_iterations=512)
            assert row['source']=='search' and row['iterations']==512
            assert row['catastropheShortcircuit']['enabled']
            if a.package:
                assert row['arenaLogging']['droppedRecords']==0
            assert not row['error'] and not row['searchInterrupted'] and not row['guardIncomplete']
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert row['decisionSeconds']<=row['budgetSeconds']+.1
            assert move in c.history.legal_moves()
            assert set(row['roots'])==set(case['roots'])
            sol=c.strategy._engine.last_solution
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
                rng=repr(c.strategy._engine.rng.getstate()),risk=row['kingGuard']['counts'],values=row['kingGuard']['values'])
            result=dict(passed=True,fingerprint=fingerprint,
                flags={n:os.environ[n] for n in ('FOW_EQ_SEED_ONCE','FOW_EQ_CF_REACH')},
                nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
                solverSha256=hashlib.sha256(Path(solver.__file__).read_bytes()).hexdigest(),
                native=str(native.__file__),solver=str(solver.__file__),
                imports={n:str(m.__file__) for n,m in sys.modules.items()
                    if n.startswith(('benchmarks.misty_','fow_chess','fow_rust','fow_bounded','numpy','chess')) and getattr(m,'__file__',None)},
                decisionSeconds=row['decisionSeconds'],strengthEvidence=False)
            if a.package:
                assert all(Path(v).resolve().is_relative_to(root) for v in result['imports'].values())
            a.output.write_text(json.dumps(result,indent=2)+'\n');completed.append(True)
        finally:c.close()
    adapter.main=fixed_main
    if a.package:
        sys.argv=[str(root/'launch.py'),'--seed',str(a.seed),'--metrics',str(a.output.with_suffix('.metrics.jsonl'))]
        runpy.run_path(str(root/'launch.py'),run_name='__main__')
    else:
        runpy.run_path(str(root/'submission/misty_v2/thp_policy.py'))['configure'](allow_unsupported=False)
        flags=['--bounded','--king-guard','--deadline-contract','--coalesced-kluss','--resolve-throughout','--idle-belief-budget']
        sys.argv=[str(root/'benchmarks/misty_catastrophe_shortcircuit/combined_adapter.py'),'--catastrophe-shortcircuit','--seed-once',
            '--correctness-plan',str(a.correctness_plan),'--correctness-arm','combined',
            *flags,'--seed',str(a.seed),'--stockfish',str(a.stockfish)]
        runpy.run_path(sys.argv[0],run_name='__main__')
    assert completed==[True]


if __name__=='__main__':main()
