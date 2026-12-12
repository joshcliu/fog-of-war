"""Exercise the actual research checkpoint ZIP as an external Linux player."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.package_checkpoint import build, NAME


def run(plan_path):
    plan=json.loads(plan_path.read_text())
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/'protocol.json')
    for k,v in (plan['hashes'] | plan['remoteHashes']).items():
        assert hashlib.sha256((ROOT/k).read_bytes()).hexdigest()==v,k
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        archive=Path(scratch)/NAME
        if 'archive' in plan:
            archive=ROOT/plan['archive']
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==plan['archiveSha256']
        else:
            assert build(archive)==plan['archiveSha256']
        package=Path(scratch)/'package'
        with ZipFile(archive) as z:z.extractall(package)
        subprocess.run(['bash',package/'build.sh'],check=True)
        scores=[]
        for index,color in enumerate(('white','black')):
            seed=plan['seed']+index
            log=out/(color+'.jsonl')
            bot=['bash',str(package/'run.sh'),'--seed',str(seed),'--metrics',str(log)]
            opponent=[sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed',str(seed+100)]
            cmds=(bot,opponent) if index==0 else (opponent,bot)
            game=referee.run_match(*cmds,match_id='package-'+color,max_plies=12)
            (out/(color+'-replay.json')).write_text(json.dumps(game))
            audit_frames(game,12)
            assert not game.get('failedSide'),game.get('privateDiagnostics')
            rows=list(map(json.loads,log.read_text().splitlines()))
            actual=[f['move'] for f in game['frames'][1+index::2]]
            assert len(rows)>=3 and len(actual)-1<=len(rows)<=len(actual)
            assert [r['move'] for r in rows]==actual[:len(rows)]
            assert all(r['decisionSource']=='search' and r['positions']>0 for r in rows)
            scores.append(dict(color=color,seed=seed,plies=len(game['frames'])-1,loggedMoves=len(rows)))
    (out/'verified.json').write_text(json.dumps(dict(sha256=plan['archiveSha256'],games=scores),indent=2)+'\n')
    print(scores,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    run(parser.parse_args().plan)
