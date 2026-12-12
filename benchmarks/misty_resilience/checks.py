"""Regression and private-history diagnostics, called only under compute lock."""
import argparse
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def checks(seed):
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_resilience import adapter, emergency, guard
    from benchmarks.misty_resilience.controller import Controller, ParentController
    from benchmarks.misty_resilience.shadow import ShadowBelief
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from referee import FowBoard, observation
    passed = []

    class Delegated(Exception): pass
    calls = []
    def execute(path, args):
        calls.append((path, args))
        raise Delegated
    flags = ['--idle-belief-budget','--seed',str(seed)]
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Flag-off path did not delegate')
    assert len(calls) == 1 and calls[0][1][2:] == flags
    assert calls[0][1][1] == str(ROOT/'benchmarks/misty_idle_budget/adapter.py')
    empty = object.__new__(Controller)
    empty.private_emergency = empty.evidence_guard = empty.shadow = False
    with patch.object(ParentController, 'play', return_value=('same', {'same':True})) as parent:
        assert empty.play([],180.,2.,17) == ('same',{'same':True})
        parent.assert_called_once_with([],180.,2.,17)
    passed.append('disabled entrypoint and controller delegate unchanged')

    # Inputs are a private fixture, never a complete hidden board.
    histories = json.loads((ROOT/'results/misty-v1-sixty-review-2026-11-03/selected-private-geometries-v1.json').read_text())
    selected = {}
    for row in histories:
        history = PrivateHistory(row['color']=='white')
        history.accept(row['privateObservation'])
        legal = history.legal_moves()
        move, report = emergency.choose(history, legal, end=time.monotonic()+.020)
        assert report['completed'] and move in legal
        selected[(row['seed'],row['ply'])] = move.uci()
    assert selected[(1642109,30)] in ('d1e1','d3f1')
    assert selected[(1643102,80)] == 'a7a8q'
    assert selected[(1643104,96)] == 'h2h1'
    passed.append('three documented emergency mistakes repaired using private input')

    board = chess.Board(None)
    board.set_piece_at(chess.A1,chess.Piece(chess.KING,chess.WHITE))
    board.set_piece_at(chess.A8,chess.Piece(chess.ROOK,chess.BLACK))
    certain, possible = emergency.attacks(board,chess.A1,chess.BLACK,{chess.A1,chess.A8})
    assert not certain and possible == ['a8']
    certain, possible = emergency.attacks(board,chess.A1,chess.BLACK,set(range(64)))
    assert certain == ['a8'] and not possible
    passed.append('unknown sliding ray is not labeled certain')

    history = PrivateHistory(chess.WHITE)
    board = FowBoard('4k3/4Q3/8/8/8/8/r7/K7 w - - 0 1')
    history.accept(observation(board,chess.WHITE))
    move, result = emergency.choose(history, history.legal_moves(), end=0., now=lambda:1.)
    assert move == chess.Move.from_uci('e7e8') and result['reason']=='visible royal capture'
    passed.append('visible royal capture outranks king danger even at expired soft budget')
    history = PrivateHistory(chess.WHITE)
    history.accept(observation(FowBoard(),chess.WHITE))
    legal = history.legal_moves()
    move, result = emergency.choose(history, legal, end=0., now=lambda:1.)
    assert move in legal and not result['completed'] and result['evaluated']==0
    passed.append('expired emergency scoring retains current legal move')

    a,b = chess.Move.from_uci('a7a8q'),chess.Move.from_uci('h2g1')
    turn = SimpleNamespace(endpoint=120,digest='private',legal_moves=(a,b),evidence_guard=[],
        king_guard=dict(completed=True,endpoint=120,digest='private',worlds=1000,
                        counts={a.uci():[1000,48],b.uci():[1000,293]},
                        values={a.uci():-.430154,b.uci():-.834600}))
    assert guard.accept_override(turn,a,b)[0]==a
    passed.append('dominated promotion-to-king override rejected')
    turn.king_guard['counts']={a.uci():[1000,1],b.uci():[1000,0]}
    turn.king_guard['values']={a.uci():.3,b.uci():.2}
    assert guard.accept_override(turn,a,b)[0]==a
    turn.king_guard['counts'][a.uci()]=[1000,300]
    assert guard.accept_override(turn,a,b)[0]==b
    turn.king_guard['counts'][b.uci()]=[1000,280]
    assert guard.accept_override(turn,a,b)[0]==a
    turn.king_guard['counts'][b.uci()]=[999,0]
    assert guard.accept_override(turn,a,b)[0]==a
    passed.append('small, overlapping or unsupported risk evidence cannot override; clear risk can')
    turn.visible_enemy_kings={a.to_square}
    assert guard.accept_override(turn,a,b)[0]==a
    assert guard.finish(turn,a)==a and turn.king_guard['output']==a.uci()
    turn.visible_enemy_kings=set()
    turn.king_guard['counts']={a.uci():[1000,300],b.uci():[1000,0]}
    assert guard.finish(turn,a)==b and turn.king_guard['output']==b.uci()
    assert turn.king_guard['changed']
    passed.append('final telemetry matches output and visible royal capture is preserved')
    turn.king_guard['digest']='old'
    try: guard.accept_override(turn,a,b)
    except ValueError: pass
    else: raise AssertionError('Stale table accepted')
    passed.append('stale guard table rejected')

    # The native shadow consumes the same observation event and authentic own
    # move but has independent state from initialization; it survives an
    # explicitly injected main-support deletion. This is not a natural rescue.
    before = FowBoard();after=before.copy(stack=False);after.push_uci('e2e4')
    history=PrivateHistory(chess.WHITE);history.accept(observation(before,chess.WHITE))
    obs=history.accept(observation(after,chess.WHITE))
    main=LedgerEnumerator(chess.WHITE,seed)
    main.update_own_move(chess.Move.from_uci('e2e4'),obs)
    shadow=ShadowBelief(chess.WHITE,seed)
    result=shadow.advance(main,time.monotonic()+.1)
    assert result['ready'] and shadow.ledger.native is not main.native
    assert shadow.ledger.digest==main.digest and len(shadow.ledger.events)==1
    assert observation(FowBoard(shadow.ledger.native.get_by_index([0])[0]),chess.WHITE)==history.current
    import fow_rust
    main.native=fow_rust.BoundedBelief([],chess.WHITE,262144,seed)
    assert not main.size and shadow.ready(main)
    saved=shadow.ledger.snapshot
    # Append a real opponent observation without allowing shadow catch-up.
    after.push_uci('e7e5');obs=history.accept(observation(after,chess.WHITE))
    main.update_opp_move(obs)
    assert not shadow.ready(main)
    shadow.advance(main,time.monotonic()+.1)
    assert shadow.ready(main)
    try: shadow.ledger.validate(saved)
    except ValueError: pass
    else: raise AssertionError('Stale shadow snapshot accepted')
    assert shadow.ledger.native.audit_queue()
    passed.append('independent native backup, FIFO catch-up and stale rejection')
    return dict(passed=True, checks=passed, seededChecks=seed, strengthEvidence=False)


def replay_review():
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_resilience.emergency import choose
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    review=json.loads((ROOT/'results/misty-v1-sixty-review-2026-11-03/review-v1.json').read_text())
    rows=[]
    for record in review['records']:
        if not record['emergencies']: continue
        # The extractor discards opponent moves and all full-board frames.
        wire,own=private_fixture(ROOT/record['replay'],record['color'])
        history=PrivateHistory(record['color']=='white')
        emergencies={r['ply']:r for r in record['emergencyDecisions']}
        recent=[]
        for ply,text in sorted(wire.items()):
            history.accept(text)
            if ply not in emergencies:
                if ply in own: recent.append(own[ply]);recent=recent[-12:]
                continue
            start=time.monotonic();legal=history.legal_moves()
            move,result=choose(history,legal,recent,end=start+.020)
            elapsed=time.monotonic()-start
            assert move in legal and result['completed'] and elapsed<=.05
            selected=next((r for r in result['scores'] if r['move']==move.uci()),None)
            if selected and selected['certainKingAttackers']:
                assert all(r['certainKingAttackers'] for r in result['scores'])
            rows.append(dict(seed=record['seed'],color=record['color'],ply=ply,
                before=own[ply],after=move.uci(),seconds=elapsed,diagnostic=result))
            recent.append(own[ply]);recent=recent[-12:]
    assert len(rows)==81
    return dict(passed=True,decisions=len(rows),changed=sum(r['before']!=r['after'] for r in rows),
        maximumSeconds=max(r['seconds'] for r in rows),rows=rows,strengthEvidence=False,
        limitation='Development regressions on known histories, not counterfactual games or held-out strength.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=('checks','replay'),required=True)
    p.add_argument('--seed',type=int,required=True)
    a=p.parse_args()
    print(json.dumps(checks(a.seed) if a.mode=='checks' else replay_review()),flush=True)


if __name__=='__main__':main()
