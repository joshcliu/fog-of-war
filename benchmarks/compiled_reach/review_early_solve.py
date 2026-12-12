"""Recheck packaged code, turn provenance, and king exposure for the closed panel."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from referee import FowBoard, chess, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_reach.early_solve import ARCHIVE
from benchmarks.submission_composition.study import read, save, sha


def review(path):
    plan = read(path)
    out = ROOT / plan['output']
    assert plan == read(out/'protocol.json')
    pins = {}
    for name, digest in {**plan['hashes'], **plan['remoteHashes']}.items():
        assert digest == sha(ROOT/name), name
        pins[name] = digest
    candidate = out/'candidate'/ARCHIVE
    build = read(out/'build.json')
    assert build['sha256'] == sha(candidate)
    with ZipFile(ROOT/plan['baseArchive']) as base, ZipFile(candidate) as new:
        assert base.namelist() == new.namelist()
        changed = [n for n in base.namelist() if base.read(n)!=new.read(n)]
        assert sorted(changed)==build['changedFiles'] and all(n.endswith(('.py','.json')) for n in changed)
    summary = read(out/'review.json')
    results = []
    for i, name in enumerate(plan['cases']):
        private = read(ROOT/name)
        val = read(ROOT/plan['validations'][i])
        assert val['view'] == private['observations'][-1] and val['side'] == private['side']
        receipts = {}
        for f in sorted(out.glob(f'case-{i:02d}-*.json')):
            mode = f.stem.split('-',2)[2]
            rec = read(f)
            pins[str(f.relative_to(ROOT))] = sha(f)
            receipts[mode] = rec
            if rec['status'] != 'decided':
                continue
            row = rec['turn']
            assert rec['caseHash']==sha(ROOT/name) and row['move']==rec['move'] and row['move'] in rec['legal']
            assert row['ply']==row['endpoint']==row['snapshot']['endpoint']==len(private['observations'])-1
            assert row['digest']==row['snapshot']['digest']
            early = row.get('earlySolve') or {}
            if early.get('ready'):
                assert early['digest']==row['digest'] and early['endpoint']==row['ply']
                assert early['move'] in rec['legal'] and early['passes']==1
            if early.get('used'):
                assert row['source']=='search_checkpoint' and row['iterations']==1 and len(row['roots'])==8
                assert row['kingGuard']['output']==row['anytimeSearch']['checkedMove']==row['move']==early['move']
                assert row['anytimeSearch']['checkedKind']=='early_king_checked_policy'
                for fen in row['roots']:
                    assert observation(FowBoard(fen),private['side']=='white')==val['view']
        checks = read(out/f'comparison-{i:02d}.json')
        risks = {}
        for mode in ['early_interrupt','base_interrupt']:
            rec=receipts[mode]
            if rec['status'] != 'decided':
                continue
            side=private['side']=='white'
            action=chess.Move.from_uci(rec['move'])
            exposed=0
            for fen in val['worlds']:
                board=FowBoard(fen)
                assert board.turn==side and observation(board,side)==val['view']
                assert action in fow_moves(board)
                board.push(action)
                if board.king(not side) is not None:
                    exposed += int(bool(board.attackers(not side,board.king(side))))
            risks[mode] = exposed/len(val['worlds'])
        if checks['validationRisk']:
            assert risks==checks['validationRisk']
        def metrics(mode):
            rec=receipts[mode]
            if rec['status']!='decided':
                return rec['status']
            row=rec['turn']
            return dict(move=rec['move'],source=row['source'],passes=row['iterations'],
                        firstCheckedSeconds=rec['firstCheckedSeconds'],early=row.get('earlySolve'),
                        error=row['error'],seconds=row['decisionSeconds'])
        results.append(dict(case=i,ply=len(private['observations'])-1,side=private['side'], risks=risks,
            failed=[k for k,v in checks['checks'].items() if not v],
            normalWideRatio=checks['normalWideRatio'],shortFirstSpeedup=checks['shortFirstSpeedup'],
            metrics={mode:metrics(mode) for mode in receipts}))
    failed=Counter(k for r in results for k in r['failed'])
    assert summary['qualified']==all(summary['gates'].values()) and len(results)==9
    assert read(out/'startup-audit.json')['initializations']==58
    return dict(package=build,passed=summary['qualified'],gate=summary['gates'],failedChecks=failed,
                firstSpeedupMedian=median(summary['shortFirstSpeedups']) if summary['shortFirstSpeedups'] else None,
                wideRatioMedian=median(summary['normalWideRatios']) if summary['normalWideRatios'] else None,
                cases=results,pins=pins,strengthGames=0)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    with compute_slot('independent early solve qualification audit'):
        save(args.output,review(args.plan))
