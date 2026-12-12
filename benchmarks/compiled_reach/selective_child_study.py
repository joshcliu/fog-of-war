"""Qualification of selective Stockfish descendant evaluation on private search worlds."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import mean,median
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compiled_reach.selective_children import build
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read,save,sha,unpack


def compare(control, selective, off):
    assert control['caseHash']==selective['caseHash']
    if off:
        assert off['caseHash']==control['caseHash']
    gaps=[];errors=[];cheap_gaps=[]
    for i,(base,row) in enumerate(zip(control['rows'],selective['rows'],strict=True)):
        reference=base['moverValues']
        actual=row['moverValues']
        assert row['fen']==base['fen'] and actual.keys()==reference.keys()
        if off:
            other=off['rows'][i]
            assert all(base[k]==other[k] for k in ('fen','moverValues','rawMoves','chosen','cheap'))
        best=max(reference.values())
        gaps.append(best-reference[row['chosen']])
        cheap=row['cheap'];cheap_move=min(cheap,key=lambda m:(-cheap[m],m))
        cheap_gaps.append(best-reference[cheap_move])
        errors.extend(abs(actual[m]-v) for m,v in reference.items())
    return dict(boards=len(gaps),speedup=control['coldSeconds']/selective['coldSeconds'],
                withinBand=mean(g<=.10 for g in gaps),meanRegret=mean(gaps),cheapMeanRegret=mean(cheap_gaps),
                meanAbsoluteValueError=mean(errors),defaultOffCompared=bool(off))


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        out.mkdir();save(out/'protocol.json',plan)
        try:
            for name,h in {**plan['hashes'],**plan['remoteHashes']}.items():
                assert sha(ROOT/name)==h,name
            work=ROOT/plan['work'];work.mkdir()
            archive=ROOT/plan['baseArchive']
            unpack(archive,work/'base',plan['remoteHashes'][plan['baseArchive']])
            arm=out/'candidate';arm.mkdir();receipt=build(archive,arm);save(out/'build.json',receipt)
            hw=hardware(plan['resources'],min(plan['resources']['maximumWorkers'],len(plan['cases'])))
            save(out/'hardware.json',hw);lanes=hw['lanes']
            os.sched_setaffinity(0,lanes[0])
            wire_result=wire(ROOT/plan['python'],arm/'package',out/'wire.jsonl',plan['wireSeed'])
            import json
            turn=json.loads((out/'wire.jsonl').read_text())
            stats=turn['selectiveChildren']
            assert stats['enabled'] and stats['lifetimeQueries']>0 and stats['lifetimeFilled']>0
            assert turn['anytimeSearch']['checkedMove']==turn['move'] and turn['error'] is None
            save(out/'wire-review.json',dict(**wire_result,counts=stats))
            slots=out/'slots';slots.mkdir();(slots/'0').touch()
            def run_lane(i,lane):
                results=[]
                for n in range(i,len(plan['cases']),len(lanes)):
                    case=ROOT/plan['cases'][n]
                    modes=['control','selective'] if n%2==0 else ['selective','control']
                    if n%6==0:modes.append('off')
                    receipts={}
                    for mode in modes:
                        dest=out/f'family-{n:02}-{mode}.json'
                        package=work/'base' if mode=='control' else arm/'package'
                        cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-I','-S','-B',
                             str(ROOT/plan['probe']),str(package),str(case),mode,str(dest)]
                        with dest.with_suffix('.log').open('x') as log:
                            subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
                                    MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=''),check=True,timeout=180)
                        receipts[mode]=read(dest)
                    result=compare(receipts['control'],receipts['selective'],receipts.get('off'))
                    save(out/f'comparison-{n:02}.json',result);results.append(result)
                return results
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                futures=[pool.submit(run_lane,i,lane) for i,lane in enumerate(lanes)]
                comparisons=[r for f in futures for r in f.result()]
            startup=audit(sorted(out.glob('family-*.startup.jsonl')),1)
            assert startup['initializations']==52 and startup['maximumConcurrentStartup']==1
            save(out/'startup-audit.json',startup)
            assert len(comparisons)==24 and sum(r['defaultOffCompared'] for r in comparisons)==4
            speed=median(r['speedup'] for r in comparisons)
            band=mean(r['withinBand'] for r in comparisons)
            error=mean(r['meanAbsoluteValueError'] for r in comparisons)
            regret=mean(r['meanRegret'] for r in comparisons)
            cheap=mean(r['cheapMeanRegret'] for r in comparisons)
            gates=dict(throughput=speed>=1.20,bestMoveFidelity=band>=.90,allActionFidelity=error<=.20,
                       beatsMaterial=regret<cheap)
            save(out/'review.json',dict(families=len(comparisons),boards=sum(r['boards'] for r in comparisons),
                package=receipt,speedup=speed,withinBand=band,meanAbsoluteValueError=error,meanRegret=regret,
                materialRegret=cheap,gates=gates,qualified=all(gates.values()),strengthGames=0))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan)
