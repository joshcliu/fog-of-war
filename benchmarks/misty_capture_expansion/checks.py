"""Native classification, exact RNG oracle, reset and unchanged-solver checks."""
import json
from pathlib import Path
import random
import sys


def run(build, mode, seed):
    sys.path[:0]=[str(build/'native'),str(build/'source/src')]
    import chess
    import fow_rust
    from referee import FowBoard, fow_moves
    from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks
    from benchmarks.misty_seed_once.checks import run as seed_checks
    from benchmarks.misty_castling_key.checks import run as castling_checks
    # The newly enabled selection policy cannot alter any equilibrium update.
    solver=native_oracle_checks(seed+1000)
    initialization=seed_checks(seed+2000)
    castling=castling_checks(seed+3000)
    cases=[]
    fixtures=[
        '4k3/8/8/8/8/r7/Q7/4K3 b - - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        'r3k3/1P6/8/8/8/8/8/4K3 w - - 0 1',
        '4k3/8/8/8/8/8/4r3/4K3 b - - 0 1',
        chess.STARTING_FEN,
    ]
    for index,fen in enumerate(fixtures):
        for mirror in (False,True):
            board=FowBoard(fen)
            if mirror:board=FowBoard(board.mirror().fen(en_passant='fen'))
            side=not board.turn
            words=random.Random(seed+len(cases)).getstate()[1]
            e=fow_rust.EqEngine(list(words[:624]),words[624])
            if mode=='on':e.enable_capture_probe(side)
            root=e.add_root_from_fen(board.fen(en_passant='fen'))
            items=e.expand_node(root,side)
            keys,children=e.node_children(root)
            e.seed_expansion(root,[0.]*len(children),side)
            bymove={chess.Move(f,t,p or None).uci():c for f,t,p,c,*_ in items}
            legal={m.uci():m for m in fow_moves(board)}
            assert set(bymove)==set(legal)
            expected=[]
            for uci,c in bymove.items():
                after=board.copy();after.push(legal[uci])
                if board.is_capture(legal[uci]) and after.king(chess.WHITE) is not None and after.king(chess.BLACK) is not None:
                    expected.append(c)
            expected=[c for c in children if c in expected]
            if mode!='original':assert e.capture_probe_children(root)==expected
            quiet=next((k for k,c in zip(keys,children) if c not in expected and not next(x[4] for x in items if x[3]==c)),None)
            assert quiet is not None
            info=e.node_infoset(root)
            for k in keys:e.seed_regret(info,k,1. if k==quiet else 0.)
            quiet_child=children[keys.index(quiet)]
            rng=random.Random(seed+len(cases)+5000);st=rng.getstate()[1]
            e.seed_select_rng(list(st[:624]),st[624])
            before=[e.regret_get(info,k) for k in keys]
            actual=[];reference=[];forced=0
            for _ in range(256):
                actual.append(e.select_leaf(root,side))
                if mode=='on' and expected and rng.random()<.25:
                    reference.append(expected[rng.randrange(len(expected))]);forced+=1
                else:
                    rng.random();reference.append(quiet_child)
            assert actual==reference, (index,mirror,'exact RNG oracle')
            assert before==[e.regret_get(info,k) for k in keys]
            # The ordinary exploring-player route must remain byte-identical.
            e.seed_select_rng(list(st[:624]),st[624])
            control=[e.select_leaf(root,not side) for _ in range(64)]
            if mode!='original':
                assert e.capture_probe_summary()==(mode=='on',256 if mode=='on' and expected else 0,forced)
                try:e.enable_capture_probe(side)
                except ValueError:pass
                else:raise AssertionError('Live tree reconfiguration accepted')
                e.set_kluss_keep_from_coalesced([root],0)
                keep=set(e.kluss_keep_snapshot())
                assert e.capture_probe_children(root)==[c for c in expected if c in keep]
                for name in ('reset_tree','reset_tree_keep_infosets','reset_for_carryover'):
                    getattr(e,name)(list(st[:624]),st[624])
                    assert e.capture_probe_summary()==(mode=='on',0,0)
            cases.append(dict(fen=board.fen(en_passant='fen'),captureChildren=expected,
                selected=actual,forced=forced,regrets=before,ordinaryExploration=control))
    return dict(passed=True,mode=mode,cases=cases,solver=solver,seedOnce=initialization,castling=castling)
