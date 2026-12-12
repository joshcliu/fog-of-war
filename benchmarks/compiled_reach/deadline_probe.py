"""One isolated private-history turn, with the archived native Mac extension."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha


def decision(plan, arm, case_path):
    work = ROOT / plan['work']
    parent = ROOT / plan['parentWork']
    source = parent/'refinement' if arm == 'parent' else work/'source'
    package = parent/'package'
    sys.path[:0] = [str(source/'src'), str(parent/'fast/native'), str(package),
                   str(package/'vendor/mit-starter')]
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(ROOT/plan['stockfish'], enabled=True)
    import os
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    from benchmarks.misty_catastrophe_shortcircuit import policy
    import chess
    import fow_bounded as runtime
    import fow_rust
    runtime.ENABLE_TREE_REFINEMENT = True
    if arm != 'parent':
        runtime.ENABLE_DEADLINE_REFINEMENT = arm == 'deadline'
    assert Path(runtime.__file__).resolve() == source/'src/fow_bounded.py'
    if arm != 'parent' and plan.get('completeDecisionFirst'):
        from benchmarks.misty_catastrophe_shortcircuit import patch as shortcut
        from fow_chess import engine_v2
        pins = read(work/'patched_sources.json')
        engine_hash = sha(Path(engine_v2.__file__))
        assert engine_hash == pins['src/fow_chess/engine_v2.py']
        # The shortcut compiler pins its input engine. Explicitly bind it to
        # this generated, recorded source revision; its AST checks still run.
        assert shortcut.ENGINE_SHA256 == sha(parent/'refinement/src/fow_chess/engine_v2.py')
        shortcut.ENGINE_SHA256 = engine_hash
    case = read(case_path)
    assert set(case) == {'observations','ownMoves','side','ply','clock','seed'}
    c = policy.Controller(case['side'] == 'white', case['seed'], catastrophe_shortcircuit=True)
    c.strategy._i_sample_size = 128
    states = []
    exit_turn = runtime.Turn.__exit__
    def capture(turn, *args):
        s = turn.solution
        states.append(dict(completed=getattr(turn, 'refinement_completed_iterations', None),
                           checkpointIterations=s.iterations if s else None,
                           reason=getattr(turn, 'refinement_stop_reason', None),
                           fullyCheckedIterations=getattr(turn, 'fully_checked_decision', {}).get('iterations'),
                           fullyCheckedMove=getattr(turn, 'fully_checked_decision', {}).get('move').uci()
                              if getattr(turn, 'fully_checked_decision', None) else None,
                           usedCheckedCheckpoint=getattr(turn, 'used_checked_checkpoint', False),
                           cachedRisks={k:len(v) for k,v in getattr(turn,'completed_risk_tables',{}).items()}))
        return exit_turn(turn, *args)
    runtime.Turn.__exit__ = capture
    try:
        deadline = time.monotonic()+120
        paused_belief_steps = 0
        for ply, obs in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                c.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            c.accept([obs])
            if not c.enum.native.finished():
                c.enum.native.advance(.005, 1)
                unfinished = not c.enum.native.finished()
                state = c.enum.native.stats()
                digest = c.enum.digest
                # The real enumerator receives an expired slice, then resumes.
                # Its cursor, retained worlds and complete private log must stay.
                c.enum.advance(time.monotonic()-1.)
                assert c.enum.native.stats() == state and c.enum.digest == digest
                paused_belief_steps += int(unfinished)
            c.enum.advance(deadline)
            if not c.enum.native.finished():
                raise RuntimeError('private reconstruction deadline')
        assert c.history.ply == case['ply'] and c.own is None
        legal = sorted(m.uci() for m in c.history.legal_moves())
        move, row = c.play([], case['clock'], 2.)
        assert move.uci() in legal
        snapshot = c.enum.snapshot
        c.enum.validate(snapshot)
        return dict(arm=arm,caseSha256=sha(case_path),legal=legal,turn=row,
                    events=len(c.enum.events),digest=c.enum.digest,checkpoint=states[-1],
                    pausedBeliefSteps=paused_belief_steps,
                    nativeSha256=sha(next(Path(fow_rust.__file__).parent.glob('*.so'))))
    finally:
        c.close()


if __name__ == '__main__':
    plan_path, arm, case_path, output = map(Path, sys.argv[1:])
    save(output, decision(read(plan_path), str(arm), case_path))
