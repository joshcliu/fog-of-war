"""Build one portable Linux challenger, verify its native solver and first protocol decision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import changed, replace
from benchmarks.submission_composition.study import read, save, sha, unpack

NAME = 'Fogitos Opponent Slip Search RC1'
ARCHIVE = 'fogitos-opponent-slip-search-rc1.zip'
LIB = 'sources/misty/fow_rust/src/lib.rs'


def assemble(parent, output, source, shared):
    with zipfile.ZipFile(parent) as archive:
        manifest = json.loads(archive.read('package-manifest.json'))
        native, = (x for x in manifest['files'] if x.startswith('correctness/native/') and x.endswith('.so'))
        label = replace(archive.read('launch.py').decode(), 'Fogitos v5 — combined correctness repair', NAME)
        label = replace(label, '    import arena_logging\n', '    import opponent_slip\n    opponent_slip.install()\n    import arena_logging\n')
        changes = {LIB:source, native:shared, 'launch.py':label.encode(),
                   'opponent_slip.py':Path(__file__).with_name('playing.py').read_bytes()}
        for name, content in changes.items():
            manifest['files'][name] = dict(bytes=len(content),sha256=hashlib.sha256(content).hexdigest())
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), experimental=True)
        changes['package-manifest.json'] = (json.dumps(manifest,indent=2)+'\n').encode()
        with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as out:
            for entry in archive.infolist():
                if entry.filename not in changes:
                    out.writestr(entry,archive.read(entry))
            for name, content in changes.items():
                entry = zipfile.ZipInfo(name,(2026,11,14,0,0,0))
                entry.create_system=3
                entry.external_attr=0o100644<<16
                entry.compress_type=zipfile.ZIP_DEFLATED
                out.writestr(entry,content)


def main(plan):
    import referee
    with compute_slot(plan['id']):
        out=ROOT/plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        for n,h in plan['hashes'].items():
            assert sha(ROOT/n)==h,n
        parent=ROOT/plan['parent']
        assert sha(parent)==plan['parentSha256']
        tmp=ROOT/'.build'/plan['id']
        tmp.mkdir(exist_ok=False)
        orig=tmp/'original'
        unpack(parent,orig,plan['parentSha256'])
        source=tmp/'fow_rust'
        shutil.copytree(orig/'sources/misty/fow_rust',source)
        lib=source/'src/lib.rs'
        lib.write_text(changed(lib.read_text()))
        rust=ROOT/plan['rustBase']
        py=ROOT/plan['python']
        env=dict(os.environ, PATH=str(rust/'cargo/bin')+os.pathsep+os.environ['PATH'],
                 RUSTUP_HOME=str(rust/'rustup'), CARGO_HOME=str(rust/'cargo'), CARGO_BUILD_JOBS='4',
                 CARGO_TARGET_DIR=str(tmp/'target'),PYO3_PYTHON=str(py))
        command=[str(py.parent/'maturin'),'build','--release','--locked','--offline','--interpreter',str(py),
                 '--out',str(tmp/'wheels')]
        with (out/'build.log').open('x') as log:
            subprocess.run(command,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
        wheel,=(tmp/'wheels').glob('*.whl')
        with zipfile.ZipFile(wheel) as archive:
            so,=(n for n in archive.namelist() if n.startswith('fow_rust/') and n.endswith('.so'))
            native=archive.read(so)
        playing=out/ARCHIVE
        assemble(parent,playing,lib.read_bytes(),native)
        cand=tmp/'candidate'
        unpack(playing,cand,sha(playing))
        for mode,package in [('parent',orig),('off',cand),('on',cand)]:
            subprocess.run([str(py),'-B',str(Path(__file__).with_name('qualify.py')),
                            str(package/'correctness/native'), mode, str(out/(mode+'.json'))],check=True,timeout=60)
        assert read(out/'off.json')==read(out/'parent.json')
        receipts={}
        for mode,package in [('parent',orig),('candidate',cand)]:
            metrics=out/(mode+'.jsonl')
            bot=referee.Bot([str(py),'-I','-S','-B',str(package/'launch.py'),'--metrics',str(metrics),
                             '--seed',str(plan['preflightSeed'])], True,180,2)
            try:
                view=referee.observation(referee.FowBoard(),True)
                bot.observe(view,0)
                move,elapsed=bot.move(180)
            finally:
                bot.close()
            row,=map(json.loads,metrics.read_text().splitlines())
            assert row['move']==move and row['error'] is None and row['kingGuard']['completed']
            assert move in {m.uci() for m in referee.fow_moves(referee.FowBoard())}
            if mode=='candidate':
                assert row['opponentSlip']['uniformProbability']==.125
                assert read(metrics.with_suffix('.launch.json'))['candidate']==NAME
            receipts[mode]=dict(move=move,elapsed=elapsed,iterations=row['iterations'],
                                changed=(row.get('opponentSlip') or {}).get('changedSetVisits'))
        for n,h in plan['hashes'].items():
            assert sha(ROOT/n)==h,n
        save(out/'qualification.json',dict(passed=True, archive=sha(playing), native=hashlib.sha256(native).hexdigest(),
             receipts=receipts, freeStrategyChecks=len(read(out/'on.json')['cases']),
             diagnosticChangedSets=read(out/'on.json')['changed'], bytes=playing.stat().st_size,
             cpus=sorted(os.sched_getaffinity(0))))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);a=p.parse_args()
    main(read(a.plan))
