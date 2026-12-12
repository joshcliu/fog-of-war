"""One private-history rebuild and full clock decision in its own Python process."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]


def main(payload,case_path,mode,out):
    case=json.loads(case_path.read_text())
    assert set(case)=={'observations','ownMoves','side','ply','clock','seed'}
    sys.path[:0]=[str(payload/'correctness/native'),str(payload/'correctness/source/src'),
                  str(payload/'runtime/site-packages'),str(payload),str(ROOT)]
    import chess
    import fow_rust
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    if mode=='compiled64':
        # Import directly; the installed payload owns the benchmarks namespace.
        import importlib.util
        spec=importlib.util.spec_from_file_location('compiled_width',Path(__file__).with_name('width_policy.py'))
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.install()
    c=policy.Controller(case['side']=='white',case['seed'],catastrophe_shortcircuit=True)
    result={}
    try:
        deadline=time.monotonic()+120.
        for ply,view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                c.own=chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            c.accept([view])
            c.enum.advance(deadline)
            if not c.enum.native.finished():
                result=dict(status='restore timeout',ply=ply)
                break
        else:
            assert c.history.ply==case['ply'] and c.history.current==case['observations'][-1] and c.own is None
            size=c.enum.size
            if size<=64:
                result=dict(status='too few reconstructed worlds',worlds=size)
            else:
                legal={m.uci() for m in c.history.legal_moves()}
                start=time.monotonic()
                move,row=c.play([],case['clock'],2.)
                elapsed=time.monotonic()-start
                assert move.uci() in legal
                result=dict(status='played',elapsed=elapsed,digest=c.enum.digest,size=size,menu=sorted(legal),
                    move=move.uci(),source=row['source'],iterations=row['iterations'],nodes=row['treeNodes'],
                    error=row['error'],budget=row['budgetSeconds'],roots=row['roots'],uci=row['uci'],
                    widened=row.get('compiledWidth64',False),enumeration=row['enumerationComplete'])
    finally:
        c.close()
    result['loadedNative']=hashlib.sha256(next(Path(fow_rust.__file__).parent.glob('*.so')).read_bytes()).hexdigest()
    with out.open('x') as f:
        json.dump(result,f,allow_nan=False)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
