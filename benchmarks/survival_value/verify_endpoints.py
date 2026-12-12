"""Verify the unmodified study's endpoint discrepancy receipts with the MIT referee."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, sha


def same_live_position(left, right):
    # An en-passant target matters even if the capturing pawn is pinned in
    # orthodox chess. position_key uses the Fog pseudo-legal capture criterion.
    return (position_key(left) == position_key(right)
            and left.castling_rights == right.castling_rights
            and left.halfmove_clock == right.halfmove_clock
            and left.fullmove_number == right.fullmove_number)


def audit(plan_path):
    plan = read(plan_path)
    out = ROOT / plan['output']
    assert read(out/'plan.json') == plan
    for name, pin in {**plan['hashes'], **plan['remoteHashes']}.items():
        assert sha(ROOT/name) == pin, name
    original = read(ROOT/plan['parentPlan'])
    report = read(out/'review.json')
    assert (report['strengthGames'], report['scoredActions']) == (0,0)
    fields = Counter()
    for row in report['rows']:
        case = read(ROOT/original['cases'][row['case']])
        base = read(ROOT/original['output']/f"{row['case']:02}-base.json")
        assert row['sameBaseEndpoints'] and len(row['receipts']) == len(base['fens']) == 32
        for r in row['receipts']:
            if 'discrepancy' not in r:
                fields[r['result']] += 1
                continue
            assert r['endpoint'] == base['fens'][r['index']]
            board = FowBoard()
            own = case['side']=='white'
            counts = Counter()
            for i,code in enumerate([*r['moves'],None]):
                assert observation(board,own) == case['observations'][i]
                counts[position_key(board)] += 1
                assert outcome(board,counts) is None
                if code is not None:
                    move = chess.Move(code&63, (code>>6)&63, (code>>12) or None)
                    assert move in fow_moves(board)
                    if board.turn==own: assert move.uci()==case['ownMoves'][str(i)]
                    board.push(move)
            ref = FowBoard(r['endpoint'])
            assert r['discrepancy']=={'ep':[chess.square_name(board.ep_square),'-']}
            assert ref.ep_square is None and not list(board.generate_pseudo_legal_ep())
            assert same_live_position(board,ref)
            assert set(fow_moves(board))==set(fow_moves(ref))
            assert all(observation(board,w)==observation(ref,w) for w in [False,True])
            fields['unusable en passant'] += 1

    pinned = FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 3')
    no_target = pinned.copy(stack=False)
    no_target.ep_square = None
    assert not pinned.has_legal_en_passant() and pinned.has_pseudo_legal_en_passant()
    assert not same_live_position(pinned,no_target)
    assert set(fow_moves(pinned))!=set(fow_moves(no_target))
    endings = Counter()
    examples = {}
    for i, case_path in enumerate(original['cases']):
        record = ROOT/original['output']/f'{i:02}-tracked.json'
        if not record.exists(): continue
        tracked = read(record)
        for path,r in zip(tracked['paths'],tracked['paired'],strict=True):
            if r['reason']!='past terminal prefix': continue
            board=FowBoard()
            counts=Counter([position_key(board)])
            for ply,code in enumerate(path,1):
                board.push(chess.Move(code&63,(code>>6)&63,(code>>12) or None))
                counts[position_key(board)]+=1
                res=outcome(board,counts)
                if res:
                    endings[res[1]]+=1
                    examples.setdefault(res[1],dict(case=i,endedPly=ply,decisionPly=len(path)))
                    break
            else: raise AssertionError('rejected witness was live')
    return dict(dispositions=fields,completedCaseTerminalReasons=endings,examples=examples,
                caseIds=[r['case'] for r in report['rows']], reportHash=sha(out/'review.json'),
                independentLegalEpControl=True,scoreComparisons=0)


if __name__=='__main__':
    with compute_slot('verify private endpoint discrepancies locally'):
        report=audit(Path(sys.argv[1]))
        with Path(sys.argv[2]).open('x') as file:
            json.dump(report,file,indent=2);file.write('\n')
        print(report)
