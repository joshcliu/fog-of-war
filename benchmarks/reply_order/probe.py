"""One isolated release search on a single read-only actor transcript."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('plan', type=Path)
    ap.add_argument('case', type=Path)
    ap.add_argument('mode', choices=('native','uniform','learned'))
    ap.add_argument('out',type=Path)
    a=ap.parse_args()
    plan=json.loads(a.plan.read_text())
    case=json.loads(a.case.read_text())
    assert set(case)=={'observations','ownMoves','side','ply','clock','seed'}
    payload=ROOT/plan['payload']
    sys.path[:0]=[str(payload/'correctness/native'),str(payload/'correctness/source/src'),
                  str(payload/'runtime/site-packages'),str(payload),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_bounded
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
    from benchmarks.reply_order.engine import ReplyOrder
    from benchmarks.continual_search.startup_admission import startup_slot
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    model=RolloutOpponent(ROOT/plan['model'])
    side=case['side']=='white'
    with startup_slot(ROOT/plan['output']/'startup-slots',2,a.out.parent/'startup.jsonl',a.mode):
        c=Controller(side,case['seed'],catastrophe_shortcircuit=True)
    def emit(row):
        with a.out.open('x') as f:
            json.dump(row,f,allow_nan=False)
    try:
        end=time.monotonic()+120.
        for ply,view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                c.own=chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            c.accept([view])
            c.enum.advance(end)
            if not c.enum.native.finished():
                emit(dict(status='restore timeout',ply=ply))
                return
        assert c.history.ply==case['ply'] and c.history.current==case['observations'][-1] and c.own is None
        worlds=c.enum.size
        if not worlds:
            emit(dict(status='empty belief',digest=c.enum.digest,worlds=worlds))
            return
        wrap=fow_bounded.wrap_eq
        probes=[]
        def instrument(engine):
            proxy=ReplyOrder(wrap(engine),model,a.mode,case['ply'],case['seed'])
            probes.append(proxy)
            return proxy
        with patch.object(fow_bounded,'wrap_eq',instrument):
            started=time.monotonic()
            move,row=c.play([],case['clock'],2.,fixed_iterations=plan['iterations'])
            elapsed=time.monotonic()-started
        assert row['uci']['hardKills']==row['uci']['restarts']==0 and row['error'] is None
        assert move.uci() in set(m.uci() for m in c.history.legal_moves())
        assert len(probes)<=1 and elapsed < case['clock']
        probe=probes[0] if probes else None
        emit(dict(status='played',side=case['side'],mode=a.mode,move=move.uci(),source=row['source'],
                  worlds=worlds,digest=c.enum.digest,roots=probe.roots if probe else {},
                  completed=probe.ordinal if probe else 0,trace=probe.trace if probe else [],
                  interventions=probe.decisions if probe else [],eligible=sum(probe.calls.values()) if probe else 0,
                  seconds=elapsed,budget=row['budgetSeconds'],iterations=row['iterations'],
                  interrupted=row['searchInterrupted'],treeNodes=row['treeNodes'],uci=row['uci']))
    finally:
        c.close()


if __name__=='__main__':
    main()
