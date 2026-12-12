"""Gate the first-policy timing, retained-action provenance and cost before any matches."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compiled_reach.early_solve import build
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack


def compare(arms, validation):
    checks = {}
    for mode, receipt in arms.items():
        if receipt.get('status') != 'decided':
            checks[mode] = False
            continue
        r = receipt['turn']
        checks[mode] = (r['move']==receipt['move'] and r['move'] in receipt['legal']
                        and r['snapshot']['endpoint']==r['endpoint'] and r['snapshot']['digest']==r['digest']
                        and r['decisionSeconds']<=r['budgetSeconds']+.05
                        and r['uci']['restarts']==0 and r['uci']['hardKills']==0)
        checked = r['anytimeSearch']
        ordinary_expiry = (mode=='base_short' and r['source']=='emergency' and bool(r['error'])
                           and 'deadline' in r['error'])
        if mode != 'base_interrupt' and not ordinary_expiry:
            checks[mode] &= (checked['checkedMove']==r['move'] and checked['checkedEndpoint']==r['endpoint']
                             and checked['checkedDigest']==r['digest'] and checked['checkedIterations']>0
                             and r['kingGuard'] is not None and r['kingGuard']['completed']
                             and r['kingGuard']['output']==r['move'])
        if mode.endswith('_interrupt'):
            checks[mode] &= receipt['injections']==1 and r['error']=='injected incomplete wide initialization'
            if mode=='early_interrupt':
                checks[mode] &= (r['source']=='search_checkpoint' and r['earlySolve']['used']
                                 and r['iterations']==1 and len(r['roots'])==8
                                 and checked['checkedKind']=='early_king_checked_policy')
            else:
                checks[mode] &= r['source']=='emergency' and not checked['checkedMove']
        else:
            checks[mode] &= r['error'] is None or ordinary_expiry
        if mode in ('early_short','early_normal','early_interrupt'):
            checks[mode] &= r['earlySolve']['ready']
    decided = [r for r in arms.values() if r.get('status')=='decided']
    checks['samePrivateInput'] = bool(decided) and len({
        (r['caseHash'],r['turn']['digest'],r['turn']['currentWorlds'],tuple(r['legal'])) for r in decided
    })==1
    if 'off_fixed' in arms:
        checks['offParity'] = (all(arms[m].get('status')=='decided' for m in ('off_fixed','base_fixed')) and
                               all(arms['off_fixed']['turn'][k]==arms['base_fixed']['turn'][k]
                                   for k in ('move','roots','iterations','treeNodes','digest')))
    def first(mode):
        return min(arms[mode].get('firstCheckedSeconds', {}).values(), default=None)
    wide_ratio = None
    base = arms['base_normal'].get('turn', {})
    early = arms['early_normal'].get('turn', {})
    if base.get('iterations') and early.get('iterations') and not early['earlySolve']['used']:
        wide_ratio = early['iterations']/base['iterations']
    first_base, first_early = first('base_short'), first('early_short')
    if first_base is None and arms['base_short'].get('status')=='decided':
        first_base = arms['base_short']['turn']['decisionSeconds']
    risk = {}
    if all(arms[m].get('status')=='decided' for m in ('base_interrupt','early_interrupt')):
        from referee import FowBoard, chess, fow_moves, observation
        for mode in ('base_interrupt','early_interrupt'):
            action = chess.Move.from_uci(arms[mode]['move'])
            dangers = []
            for fen in validation['worlds']:
                board = FowBoard(fen)
                side = validation['side']=='white'
                assert board.turn==side and observation(board,side)==validation['view'] and action in fow_moves(board)
                board.push(action)
                dangers.append(int(board.king(not side) is not None and board.is_attacked_by(not side,board.king(side))))
            risk[mode] = sum(dangers)/len(dangers)
    return dict(checks=checks, validationRisk=risk, firstBase=first_base, firstEarly=first_early, normalWideRatio=wide_ratio,
                normalRootsSame=bool(base.get('roots')) and base.get('roots')==early.get('roots'),
                shortFirstSpeedup=first_base/first_early if first_base and first_early else None)


def main(path):
    plan=read(path)
    out=ROOT/plan['output']
    with compute_slot(plan['id']):
        out.mkdir()
        save(out/'protocol.json',plan)
        try:
            for name, pin in {**plan['hashes'], **plan['remoteHashes']}.items():
                assert sha(ROOT/name)==pin, name
            work=ROOT/plan['work']
            work.mkdir()
            base=ROOT/plan['baseArchive']
            unpack(base,work/'base',sha(base))
            candidate=out/'candidate'
            candidate.mkdir()
            built=build(base,candidate)
            save(out/'build.json',built)
            hw=hardware(plan['resources'],len(plan['cases']))
            save(out/'hardware.json',hw)
            lanes=hw['lanes']
            (out/'slots').mkdir()
            (out/'slots/0').touch()
            def lane(i,cpus):
                for n in range(i,len(plan['cases']),len(lanes)):
                    modes=['base_short','early_short','base_normal','early_normal','base_interrupt','early_interrupt']
                    if n%2:
                        modes = [modes[j] for j in (1,0,3,2,5,4)]
                    if n in (1,4):
                        modes += ['base_fixed','off_fixed']
                    arms={}
                    for mode in modes:
                        dest=out/f'case-{n:02}-{mode}.json'
                        package=work/'base' if mode.startswith('base') else candidate/'package'
                        with dest.with_suffix('.log').open('x') as log:
                            subprocess.run(['taskset','-c',','.join(map(str,cpus)),str(ROOT/plan['python']),
                                '-I','-S','-B',str(ROOT/plan['probe']),str(package),str(ROOT/plan['cases'][n]),mode,str(dest)],
                                cwd=ROOT,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
                                OMP_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=''),stdout=log,stderr=subprocess.STDOUT,
                                check=True,timeout=200)
                        arms[mode]=read(dest)
                    save(out/f'comparison-{n:02}.json',compare(arms,read(ROOT/plan['validations'][n])))
            with ThreadPoolExecutor(max_workers=len(lanes)) as ex:
                fs=[ex.submit(lane,i,cpus) for i,cpus in enumerate(lanes)]
                for f in fs:
                    f.result()
            results=[read(out/f'comparison-{n:02}.json') for n in range(len(plan['cases']))]
            startup=audit(sorted(out.glob('case-*.startup.jsonl')),1)
            assert startup['initializations']==6*len(results)+4
            save(out/'startup-audit.json',startup)
            wire_receipt=wire(ROOT/plan['python'],candidate/'package',out/'wire.jsonl',plan['wireSeed'])
            save(out/'wire-review.json',wire_receipt)
            wire_row=read(out/'wire.jsonl')
            assert wire_row['currentWorlds']<=8 and not wire_row['earlySolve']['attempted']
            hold=results[1:]
            ratios=[r['normalWideRatio'] for r in hold if r['normalWideRatio'] is not None]
            speeds=[r['shortFirstSpeedup'] for r in hold if r['shortFirstSpeedup'] is not None]
            risks = [r['validationRisk'] for r in hold if r['validationRisk']]
            dev = results[0]['validationRisk']
            gates=dict(heldOutExposure=len(risks)==len(hold) and sum(r['early_interrupt']-r['base_interrupt'] for r in risks)<=0,
                       developmentEscape=dev.get('early_interrupt')==0 and dev.get('base_interrupt')==1,
                       integrity=all(all(r['checks'].values()) for r in results),
                       matchedWideRoots=all(r['normalRootsSame'] for r in hold),
                       firstPolicy=len(speeds)==len(hold) and median(speeds)>=2,
                       wideWork=len(ratios)==len(hold) and median(ratios)>=.85)
            save(out/'review.json',dict(package=built, decisions=startup['initializations'], cases=len(results),
                gates=gates, qualified=all(gates.values()), normalWideRatios=ratios, shortFirstSpeedups=speeds,
                strengthGames=0))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)))
            raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',required=True,type=Path)
    main(parser.parse_args().plan)
