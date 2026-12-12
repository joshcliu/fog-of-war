"""Identify exactly which serialized board fields caused the three failed assertions."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.survival_value import private_continuation as continuation
from benchmarks.survival_value.witness_probe import run
from referee import FowBoard, fow_moves, observation, position_key


def inspect_case(plan, index, native):
    receipts = []
    original = continuation.reconstruct

    def compare(case, moves, fen, cache, branches):
        try:
            ctx, reason = original(case, moves, fen, cache, branches)
        except AssertionError as error:
            frame = error.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            if frame.tb_frame.f_code is not original.__code__ or 'archived' not in frame.tb_frame.f_locals:
                raise
            # Repeat from move one independently of the branch cache.
            board = FowBoard()
            for code in moves:
                board.push(continuation.decode(code))
            assert board.fen(en_passant='fen') == frame.tb_frame.f_locals['board'].fen(en_passant='fen')
            archived = FowBoard(fen)
            fields = ['pieces', 'turn', 'castling', 'ep', 'halfmove', 'fullmove']
            real, saved = board.fen(en_passant='fen').split(), archived.fen(en_passant='fen').split()
            diff = {key: [a,b] for key,a,b in zip(fields,real,saved,strict=True) if a != b}
            receipts.append(dict(index=len(receipts), discrepancy=diff, moves=moves, endpoint=fen,
                pseudoLegalEP=[m.uci() for m in board.generate_pseudo_legal_ep()],
                sameRefereeKey=position_key(board)==position_key(archived),
                sameLegal=set(fow_moves(board))==set(fow_moves(archived)),
                sameBothViews=all(observation(board,s)==observation(archived,s) for s in [False,True])))
        else:
            receipts.append(dict(index=len(receipts), result=reason or 'exact'))
        return None, 'no action scoring in endpoint audit'

    continuation.reconstruct = compare
    try:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'positions.json'
            run(plan,index,'tracked',native,dest)
            result = read(dest)
    finally:
        continuation.reconstruct = original
    baseline = read(ROOT / plan['output'] / f'{index:02}-base.json')
    assert result['fens'] == baseline['fens'] and result['milestones']==baseline['milestones']
    assert len(receipts)==len(result['fens'])
    return dict(case=index, sameBaseEndpoints=True, roots=len(receipts), receipts=receipts)


def main(path):
    p = read(path)
    with compute_slot(p['id']):
        for key,pin in {**p['hashes'], **p['remoteHashes']}.items():
            assert sha(ROOT/key)==pin,key
        parent = read(ROOT/p['parentPlan'])
        native = ROOT/'.build'/parent['id']/'native'
        assert sha(next((native/'fow_rust').glob('*.so'))) == read(ROOT/parent['output']/'build.json')['module']
        os.environ['OPENBLAS_NUM_THREADS']='1'
        out = ROOT/p['output']
        out.mkdir()
        save(out/'plan.json',p)
        rows = [inspect_case(parent,i,native) for i in p['cases']]
        save(out/'review.json',dict(rows=rows,strengthGames=0,scoredActions=0))

if __name__=='__main__':
    main(Path(sys.argv[1]))
