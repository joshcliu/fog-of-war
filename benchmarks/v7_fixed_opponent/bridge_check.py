"""Check bounded conditional reconstruction against complete small private game trees."""
from collections import defaultdict
import hashlib
import json
from math import isclose
from pathlib import Path
import sys

from benchmarks.v7_fixed_opponent import bridge, linked_study as study, linked_replies as linked

ID='local-v7-private-endpoint-bridge-2026-11-27-v1'
PLAN=study.ROOT/'benchmarks/plans'/(ID+'.json')
OUT=study.ROOT/'results'/ID


def enroll():
    files=[Path(__file__),Path(bridge.__file__),Path(linked.__file__),Path(linked.forecast.__file__),
           Path(linked.forecast.referee.__file__),study.PLAN]
    study.write(PLAN,dict(id=ID,pins={str(f.relative_to(study.ROOT)):study.native.digest(f) for f in files},
        fixtures=[dict(seat='white',moves=['g1f3','g8f6','g2g3','b8c6']),
                  dict(seat='black',moves=['b1c3','d7d5','g1f3'])],
        seed=3653100012,expansions=128,particles=128,reference=2000,extraEndpoints=8,
        design='Freeze two opening fixtures with two hidden enemy moves each. Exhaustively reconstruct each acting private history under the course rules. Test the specified position plus the first eight other exact endpoint FENs ordered by SHA-256. The ordinary proposal uses 128 weighted trajectories once per private input. The bridge spends at most 128 node expansions separately per requested endpoint. These are distinct budgets. Compare every returned defender transcript and its conditional weight to the exhaustive set. Include a zero-budget refusal and an endpoint of the right ply with incompatible piece layout. No native workers, games, or playing strength claim.',
        gate='At least one extra recovered endpoint in each attacking color, identical complete supports and conditional weights on all completed enumerations, empty answers for incomplete work, and complete correct exclusion of the incompatible fixture. Never infer a negative witness from an exhausted computation.'))


def distribution(paths):
    weights=defaultdict(float)
    total=sum(p.weight for p in paths)
    for p in paths:
        weights[p.views,p.own]+=p.weight/total
    return dict(weights)


def check(case, p):
    ref=linked.forecast.referee
    us=case['seat']=='white'
    board=ref.FowBoard()
    sights=[ref.observation(board,us)]
    own=[]
    for name in case['moves']:
        own.append(name if board.turn==us else None)
        board.push(board.parse_uci(name))
        sights.append(ref.observation(board,us))
    special=linked.fen(board)
    # Direct count of all legal histories is bounded by the first mover's
    # 20 options times the largest opening reply menu in these fixtures.
    assert len([m for m in own if m is None])==2
    all_paths=linked.forecast.reconstruct(case['seat'],sights,own,p['reference'],p['seed'])
    # Independently count without resampling to establish that no intermediate
    # cap discarded a history even when the observation then narrows again.
    frontier=[ref.FowBoard()]
    for i,our_move in enumerate(own):
        nxt=[]
        for b in frontier:
            for m in ref.fow_moves(b):
                if our_move is not None and our_move!=m.uci():
                    continue
                tmp=b.copy(stack=False)
                tmp.push(m)
                if ref.observation(tmp,us)==sights[i+1]:
                    nxt.append(tmp)
        assert len(nxt)<=p['reference']
        frontier=nxt
    byfen=defaultdict(list)
    for path in all_paths:
        byfen[linked.fen(path.board)].append(path)
    approx=linked.forecast.reconstruct(case['seat'],sights,own,p['particles'],p['seed'])
    represented={linked.fen(path.board) for path in approx}
    ordered=sorted(set(byfen)-{special},key=lambda f:hashlib.sha256(f.encode()).digest())
    endpoints=[special]+ordered[:p['extraEndpoints']]
    rows=[]
    for endpoint in endpoints:
        result=bridge.reconstruct(case['seat'],sights,own,endpoint,p['expansions'])
        true=distribution(byfen[endpoint])
        recovered=distribution(result.paths)
        if result.complete:
            assert true.keys()==recovered.keys()
            assert all(isclose(true[k],recovered[k],abs_tol=1e-12) for k in true)
        else:
            assert not recovered
        assert true
        rows.append(dict(fen=endpoint,transcripts=len(true),ordinaryPresent=endpoint in represented,
                         complete=result.complete,expanded=result.expanded,pruned=result.pruned))
    assert rows[0]['transcripts']>=2
    zero=bridge.reconstruct(case['seat'],sights,own,special,0)
    assert not zero.complete and not zero.paths
    bad=board.copy(stack=False)
    bad.remove_piece_at(bad.king(us))
    negative=bridge.reconstruct(case['seat'],sights,own,linked.fen(bad),p['expansions'])
    # A nonexistent own king contradicts the final sight before any tree work.
    assert not negative.paths
    return dict(seat=case['seat'],endpoints=len(byfen),histories=len(all_paths),tested=rows,
                extraRecovered=sum(r['complete'] and not r['ordinaryPresent'] for r in rows),
                negativeComplete=negative.complete)


def run():
    p=study.read(PLAN)
    assert all(study.native.digest(study.ROOT/k)==v for k,v in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        rows=[check(case,p) for case in p['fixtures']]
        study.write(OUT/'result.json',dict(protocol=study.native.digest(PLAN),panels=rows,
                    qualifies=all(r['extraRecovered']>=1 and r['negativeComplete'] for r in rows)))
    except BaseException as exc:
        study.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        enroll()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit('use register or no arguments')
