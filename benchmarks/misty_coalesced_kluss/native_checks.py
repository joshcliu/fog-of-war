"""Exact native graph checks and bounded dense-clique timing, no game score."""
import json
import random
import time
from pathlib import Path
import sys
import fow_rust
import chess


def engine(seed):
    st=random.Random(seed).getstate()[1]
    return fow_rust.EqEngine(list(st[:624]),st[624])


def main():
    output=Path(sys.argv[1]);seed=int(sys.argv[2]);counts=[]
    # Dense information clique: original scans N peers for every visited node.
    # Parent/child edges remain a legal graph fixture; all hist hashes are zero.
    timings=[]
    for n in (512,2048,4096):
        engines=[engine(seed),engine(seed)]
        for e in engines:
            ids=[e.add_node(True,False,0.,0.,0 if i==0 else 1) for i in range(n)]
            e.link_children(0,list(range(1,n)),ids[1:])
        elapsed=[]
        for e,method in zip(engines,('set_kluss_keep_from','set_kluss_keep_from_coalesced')):
            t=time.perf_counter();getattr(e,method)([0],2);elapsed.append(time.perf_counter()-t)
        assert engines[0].kluss_keep_snapshot()==engines[1].kluss_keep_snapshot()==list(range(n))
        timings.append(dict(nodes=n,legacySeconds=elapsed[0],coalescedSeconds=elapsed[1],speedup=elapsed[0]/elapsed[1]))
    assert timings[-1]['speedup']>=4., 'dense-clique mechanism gain below preregistered4x'
    # Genuine chess expansions exercise both observation histories, propagation
    # to older nodes, unchanged-tree updates, source changes and cutoff rebuilds.
    for s in range(seed,seed+3):
        rng=random.Random(s);engines=[engine(s),engine(s)];roots=[]
        boards=[chess.Board()]
        for moves in [('e2e4','e7e5'),('d2d4','d7d5'),('g1f3','g8f6')]:
            b=chess.Board()
            for u in moves:b.push_uci(u)
            boards.append(b)
        for e in engines:roots.append([e.add_root_from_fen(b.fen()) for b in boards])
        assert roots[0]==roots[1];leaves=list(roots[0]);expansions=0
        for i in range(128):
            if not leaves:break
            nid=leaves.pop(rng.randrange(len(leaves)))
            children=[e.expand_node(nid,True) for e in engines]
            assert children[0]==children[1]
            leaves.extend(c[3] for c in children[0] if not c[4]);expansions+=1
            k=(i//17)%4
            for e,method in zip(engines,('set_kluss_keep_from','set_kluss_keep_from_coalesced')):
                getattr(e,method)(roots[0],k)
            expected=engines[0].kluss_keep_snapshot()
            assert expected==engines[1].kluss_keep_snapshot(),(s,i,k)
            # The full legacy BFS is an independent oracle for incremental state.
            if i%8==0:
                engines[0].clear_kluss_keep();engines[0].set_kluss_keep_from(roots[0],k)
                assert engines[0].kluss_keep_snapshot()==expected
            # Unchanged-tree calls must leave membership untouched.
            engines[1].set_kluss_keep_from_coalesced(roots[0],k)
            assert engines[1].kluss_keep_snapshot()==expected
        counts.append(dict(seed=s,expansions=expansions))
    output.write_text(json.dumps(dict(passed=True,denseTimings=timings,growthChecks=counts),indent=2)+'\n')

if __name__=='__main__':main()
