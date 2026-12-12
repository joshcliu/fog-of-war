"""Freeze and qualify a portable Linux package containing the joint player."""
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
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_search.native import changed
from benchmarks.opponent_slip.native import replace
from benchmarks.submission_composition.study import read, save, sha, unpack

NAME = "Fogitos Private Policy and Value RC1"
ARCHIVE = "fogitos-private-policy-value-rc1.zip"
LIB = "sources/misty/fow_rust/src/lib.rs"


def assemble(parent, archive, source, shared, weights):
    with zipfile.ZipFile(parent) as original:
        manifest = json.loads(original.read("package-manifest.json"))
        native, = (p for p in manifest["files"] if p.startswith("correctness/native/") and p.endswith(".so"))
        launch = replace(original.read("launch.py").decode(), "Fogitos v5 — combined correctness repair", NAME)
        launch = replace(launch, "    args = parser.parse_args()", """    parser.add_argument('--full-menu-mode', choices=('native','ordering','value','both'), default='native')
    args = parser.parse_args()""")
        launch = replace(launch, "    import arena_logging", """    if args.full_menu_mode != 'native':
        import full_menu_playing
        full_menu_playing.install(args.full_menu_mode, ROOT/'full-menu-weights.json')
    import arena_logging""")
        changes = {LIB: source.read_bytes(), native: shared, "launch.py": launch.encode(),
                   "full_menu_playing.py": Path(__file__).with_name("playing.py").read_bytes(),
                   "full_menu_player.py": (ROOT/"research/full_menu_player.py").read_bytes(),
                   "full-menu-weights.json": weights.read_bytes()}
        for path, data in changes.items():
            manifest["files"][path] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        manifest.update(candidate=NAME, baseArchiveSha256=sha(parent), modelSha256=sha(weights), experimental=True)
        changes["package-manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as out:
            for entry in original.infolist():
                if entry.filename not in changes:
                    out.writestr(entry, original.read(entry))
            for path, data in changes.items():
                entry = zipfile.ZipInfo(path, (2026,11,16,0,0,0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                out.writestr(entry, data)


def build(plan, out):
    import referee
    def verify():
        for path, digest in plan['hashes'].items():
            assert sha(ROOT/path) == digest, path
    verify()
    parent = ROOT/plan['parent']
    tmp = ROOT/'.build'/plan['id']
    tmp.mkdir(exist_ok=False)
    original = tmp/'original'
    unpack(parent, original, plan['parentSha256'])
    source = tmp/'fow_rust'
    shutil.copytree(original/'sources/misty/fow_rust',source)
    lib = source/'src/lib.rs'
    lib.write_text(changed(lib.read_text()))
    py = ROOT/plan['python']
    rust = ROOT/plan['rustBase']
    env = dict(os.environ, PATH=str(rust/'cargo/bin')+os.pathsep+os.environ['PATH'],
               RUSTUP_HOME=str(rust/'rustup'), CARGO_HOME=str(rust/'cargo'), CARGO_BUILD_JOBS='4',
               CARGO_TARGET_DIR=str(tmp/'target'), PYO3_PYTHON=str(py))
    with (out/'build.log').open('x') as log:
        subprocess.run([str(py.parent/'maturin'),'build','--release','--locked','--offline',
                        '--interpreter',str(py),'--out',str(tmp/'wheels')], cwd=source,env=env,
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
    wheel, = (tmp/'wheels').glob('*.whl')
    with zipfile.ZipFile(wheel) as z:
        so, = (n for n in z.namelist() if n.startswith('fow_rust/') and n.endswith('.so'))
        shared = z.read(so)
    archive = out/ARCHIVE
    assemble(parent, archive, lib, shared, ROOT/plan['weights'])
    candidate = tmp/'candidate'
    unpack(archive,candidate,sha(archive))
    for prefix,package in [('parent',original),('off',candidate),('both',candidate)]:
        subprocess.run([py,'-B',Path(__file__).with_name('qualify.py'),package,prefix,out/(prefix+'.json')],check=True)
    assert read(out/'parent.json') == read(out/'off.json'), 'default-off parity failed'
    receipts = {}
    for mode in ('native','ordering','value','both'):
        metrics = out/(mode+'.jsonl')
        bot = referee.Bot([str(py),'-I','-S','-B',str(candidate/'launch.py'),'--full-menu-mode',mode,
                          '--metrics',str(metrics),'--seed',str(plan['preflightSeed'])],True,180,2)
        try:
            board = referee.FowBoard()
            bot.observe(referee.observation(board,True),0)
            move, elapsed = bot.move(180)
        finally:
            bot.close()
        row, = map(json.loads,metrics.read_text().splitlines())
        work = row.get('fullMenuSearch',{})
        receipts[mode] = dict(move=move,elapsed=elapsed,iterations=row['iterations'],work=work,error=row['error'])
        save(out/(mode+'-protocol.json'),receipts[mode])
        assert row['move']==move and row['error'] is None and move in {m.uci() for m in referee.fow_moves(board)}
        assert bool(work.get('orderedNodes')) == (mode in ('ordering','both'))
        assert bool(work.get('changedLeaves')) == (mode in ('value','both'))
    verify()
    save(out/'qualification.json',dict(passed=True,archive=sha(archive),native=hashlib.sha256(shared).hexdigest(),
         model=sha(ROOT/plan['weights']),receipts=receipts,privateChecks=read(out/'both.json')['checks']))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    plan=read(parser.parse_args().plan)
    with compute_slot(plan['id']):
        out=ROOT/plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        try:
            build(plan,out)
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise
