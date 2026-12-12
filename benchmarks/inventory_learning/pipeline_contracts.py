"""One-epoch pipeline fixture using only already consumed training families."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.learning_data import read, save, sha


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            assert plan['fixtureOnly'] and plan['fit']['epochs']==1
            source=read(ROOT/plan['qualification'])
            assert source['passed'] and source['trainingFamiliesOnly']
            by_game={}
            for row in source['streams']:by_game.setdefault(row['game'],[]).append(row)
            games=[]
            for entry in plan['games']:
                rows=sorted(by_game[entry['id']],key=lambda x:x['side']=='black')
                assert len(rows)==2 and [r['side'] for r in rows]==['white','black']
                games.append(dict(id=entry['id'],group=rows[0]['group'],split=entry['split'],streams=rows))
            save(out/'data-index.json',dict(games=games,excluded=[],admitted=True,fixtureOnly=True))
            env=dict(os.environ,PYTHONPATH=str(ROOT),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
            def run(script,folder,extra):
                folder.mkdir(exist_ok=False)
                command=[sys.executable,'-B',str(ROOT/script),'--plan',str(args.plan.resolve()),'--output',str(folder),*map(str,extra)]
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    result=subprocess.run(command,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,timeout=180)
                save(folder/'execution.json',dict(command=command,returncode=result.returncode))
                assert result.returncode==0,folder
            selected={}
            for seed in plan['fit']['seeds']:
                for arm in plan['fit']['arms']:
                    key=f'{arm}-{seed}';folder=out/key
                    run('benchmarks/inventory_learning/fit.py',folder,['--arm',arm,'--seed',seed,'--device','cpu'])
                    selected[key]=read(folder/'result.json')['selected']
            save(out/'selected-before-test.json',selected)
            for seed in plan['fit']['seeds']:
                for arm in plan['fit']['arms']:
                    for decoder in (('inventory','raw') if arm=='raw_train' else ('inventory',)):
                        folder=out/f'evaluate-{arm}-{seed}-{decoder}'
                        run('benchmarks/inventory_learning/evaluate.py',folder,
                            ['--arm',arm,'--seed',seed,'--decoder',decoder])
            run('benchmarks/inventory_learning/review.py',out/'review',[])
            review=read(out/'review/result.json');assert review['integrityPassed']
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'contracts.json',dict(passed=True,fixtureOnly=True,fitWorkers=4,evaluationWorkers=6,
                allSelectedBeforeTest=True,independentReviewPassed=True,predictionGateIsNotEvidence=True,
                heldOutResearchDataOpened=False,defaultChanged=False,arenaUpload=False))
            print('Paired fitting/sealing/evaluation pipeline contracts passed on training fixtures.')
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)))
        raise


if __name__=='__main__':main()
