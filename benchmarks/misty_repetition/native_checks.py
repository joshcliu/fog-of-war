"""Native draw terminal contracts and actual expansion/evaluation seam checks."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import time

import chess
from referee import FowBoard, fow_moves, outcome, position_key
from benchmarks.misty_information_cost.native_checks import engine
from benchmarks.misty_repetition.contracts import rejects, certificate
from benchmarks.misty_repetition.indexed_contracts import draw_ledger
from benchmarks.misty_repetition.knowledge import ExactHistory
from benchmarks.misty_repetition.search_hook import DrawContext, bind_search


def state(e, r):
    keys, cs = e.node_children(r)
    return (e.root_child_values([r], True),
            [(c, e.node_is_terminal(c), e.node_leaf_value(c), e.node_children(c)) for c in cs])


def fresh(seed, fen=chess.STARTING_FEN):
    e = engine(seed); r = e.add_root_from_fen(fen)
    rows = e.expand_node(r, chess.Board(fen).turn)
    return e, r, rows


def invalid(seed):
    checked = []
    for case in ('empty','duplicate','wrong-parent','stale-fen','bad-id','oversize',
                 'seeded','expanded','partial-invalid','cost-before','cost-after','royal','captured'):
        fen = chess.STARTING_FEN
        if case == 'royal': fen = '4k3/4r3/8/8/8/8/P7/4K3 w - - 0 1'
        if case == 'captured': fen = '4k3/4R3/8/8/8/8/8/4K3 w - - 0 1'
        e,r,rows = fresh(seed,fen); c = rows[0][3]
        if case == 'royal': c = next(t[3] for t in rows if t[:2] == (chess.A2,chess.A3))
        if case == 'captured': c = next(t[3] for t in rows if t[4])
        requests = [(c,e.node_fen(c))]; parent = r
        if case == 'empty': requests = []
        elif case == 'duplicate': requests *= 2
        elif case == 'wrong-parent': parent = c
        elif case == 'stale-fen': requests = [(c,fen)]
        elif case == 'bad-id': requests = [(999999,fen)]
        elif case == 'oversize': requests *= 257
        elif case == 'seeded': e.seed_expansion(r,[.4]*len(rows),True)
        elif case == 'expanded': e.expand_node(c,True)
        elif case == 'partial-invalid': requests += [(rows[1][3],fen)]
        elif case == 'cost-before': e.set_root_information_costs([r],[[.01]*len(rows)],True)
        elif case == 'cost-after': e.mark_new_children_draws_atomic(r,requests)
        before = state(e,r)
        if case == 'cost-after':
            rejects(lambda:e.set_root_information_costs([r],[[.01]*len(rows)],True))
        else: rejects(lambda:e.mark_new_children_draws_atomic(parent,requests))
        assert state(e,r) == before, case
        checked.append(case)
    return checked


def primitives(seed):
    results = []
    for side in (True,False):
        fen = chess.STARTING_FEN if side else chess.Board().mirror().fen()
        # Mirroring the initial board flips the side to move.
        e,r,rows = fresh(seed,fen); marked = rows[len(rows)//2][3]
        e.mark_new_children_draws_atomic(r,[(marked,e.node_fen(marked))])
        assert e.node_is_terminal(marked) and e.node_leaf_value(marked) == 0
        assert e.expand_node(marked,side) == []
        for _ in range(3):
            e.seed_expansion(r,[.75]*len(rows),side)
            assert e.node_leaf_value(marked) == 0
        keys,cs = e.node_children(r)
        # Independent tree mirror receives exactly the corrected game utility.
        ref = engine(seed); rr = ref.add_node(side,False,0.,0.,1)
        rc = [ref.add_node(not side,True,0. if c==marked else .75,
                          0. if c==marked else (.75 if side else -.75),i+2)
              for i,c in enumerate(cs)]
        ref.link_children(rr,keys,rc)
        ref.seed_expansion(rr,[0. if c==marked else .75 for c in cs],side)
        for _ in range(8):
            e.equilibrium_pass_reach_weighted([r],side,[1.])
            ref.equilibrium_pass_reach_weighted([rr],side,[1.])
            assert e.root_node_values([r],side) == ref.root_node_values([rr],side)
            assert e.root_child_values([r],side) == ref.root_child_values([rr],side)
        results.append(dict(side=side,passes=8,protectedFromReseeding=True,terminalOracle=True))
    return results


class ConstantEvaluator:
    def evaluate_children(self, board, perspective):
        return {m:.875 for m in fow_moves(FowBoard(board.fen(en_passant='fen')))}


def expand(e, r, side):
    from fow_chess.cfr import gt_cfr
    return gt_cfr._rust_expand_and_seed(e,r,ConstantEvaluator(),side,gt_cfr._DEFAULT_RULES,side)


def hooks(seed):
    from fow_chess.cfr import gt_cfr
    result = []
    for mirror in (False,True):
        history = draw_ledger(mirror); side = history.side
        e = engine(seed); r = e.add_root_from_fen(history.current.fen(en_passant='fen'))
        before = deepcopy(history.__dict__)
        with bind_search(e,r,history,deadline=time.monotonic()+10) as ctx:
            expand(e,r,side)
            _,cs = e.node_children(r)
            own = chess.Move.from_uci('d3d5' if mirror else 'd6d4')
            board = history.current.copy(stack=False); board.push(own)
            chosen = next(c for c in cs if position_key(FowBoard(e.node_fen(c)))==position_key(board))
            expand(e,chosen,side)
            reply = chess.Move.from_uci('g2h1' if mirror else 'g7h8'); board.push(reply)
            counts = Counter(history.counts); counts[position_key(board)] += 1
            assert outcome(board,counts)==('1/2-1/2','Threefold repetition')
            _, replies = e.node_children(chosen)
            draw = next(c for c in replies if position_key(FowBoard(e.node_fen(c)))==position_key(board))
            assert e.node_is_terminal(draw) and e.node_leaf_value(draw)==0
            assert draw in dict(ctx.marked)
            assert e.root_child_values([chosen],side)[0][replies.index(draw)][1] == 0
            # Duplicate context, wrong engine and fabricated roots are refused.
            rejects(lambda: DrawContext(e,chosen,history,deadline=time.monotonic()+10))
            rejects(lambda: ctx(engine(seed),r,[]))
            try:
                with bind_search(e,r,history,deadline=time.monotonic()+10): pass
            except ValueError: pass
            else: raise AssertionError('Nested context accepted')
        assert gt_cfr._CERTIFIED_DRAW_HOOK is None
        assert history.__dict__ == before
        result.append(dict(mirror=mirror,marked=len(ctx.marked),thirdOccurrence=draw,
                           stockfishOverwriteBlocked=True))
        # Cancellation at any child check publishes no partial draw batch.
        e,r,rows = fresh(seed,history.current.fen(en_passant='fen'))
        ctx = DrawContext(e,r,history,deadline=-1)
        previous = state(e,r); returned=ctx(e,r,rows)
        assert returned==rows and state(e,r)==previous and ctx.cancelled==1
        for kind in ('committed','lost','counts','future'):
            broken=deepcopy(history)
            if kind=='committed':broken.committed='d6d4'
            elif kind=='lost':broken.support_lost=True
            elif kind=='counts':broken.counts['fake']=2
            else:broken.witnesses[1000]=next(iter(broken.witnesses.values()))
            rejects(lambda:DrawContext(e,r,broken,deadline=time.monotonic()+10))
    return result


def private(plan, root):
    streams=json.loads((root/plan['privateInputs']).read_text())['streams']
    predictions=[]; exact=eligible=marks=0; maximum=0.
    for stream in streams:
        h=ExactHistory(stream['side']=='white',complete_origin=True)
        for item in stream['decisions']:
            h.observe(item['certificate'])
            if h.current is not None:
                exact+=1
                if max(h.counts.values(),default=0)>=2:
                    eligible+=1; e=engine(plan['contractSeed']+eligible)
                    r=e.add_root_from_fen(h.current.fen(en_passant='fen'))
                    start=time.monotonic()
                    with bind_search(e,r,h,deadline=start+plan['querySeconds']) as ctx:
                        expand(e,r,h.side)
                        for child in list(e.node_children(r)[1]):
                            if not e.node_is_terminal(child): expand(e,child,h.side)
                    elapsed=time.monotonic()-start; maximum=max(maximum,elapsed)
                    assert not ctx.cancelled and elapsed<plan['querySeconds']
                    for cid,fen in ctx.marked:
                        board=FowBoard(fen); counts=Counter(h.counts);counts[position_key(board)]+=1
                        assert outcome(board,counts)==('1/2-1/2','Threefold repetition')
                        assert e.node_is_terminal(cid) and e.node_leaf_value(cid)==0
                    marks+=len(ctx.marked)
                    predictions.append(dict(case=stream['case'],side=stream['side'],ply=h.ply,
                                            marked=ctx.marked,seconds=elapsed))
            h.commit(item['ownMove'])
    assert exact==87 and marks>=1
    assert any(p['case']=='b-screen-82810002-white' and p['side']=='white'
               and p['ply']==106 and p['marked'] for p in predictions)
    return dict(passed=True,exactQueries=exact,eligibleQueries=eligible,markedNodes=marks,
                maxSeconds=maximum,queries=predictions,truthInputs=False)


def run(seed):
    return dict(passed=True,invalid=invalid(seed),primitive=primitives(seed),hook=hooks(seed))
