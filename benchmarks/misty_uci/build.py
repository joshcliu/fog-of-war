"""Create an isolated verified upstream copy plus the opt-in candidate patch."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_bridge.install import extract_regular, sha


def replace(path, before, after, count=1):
    s = path.read_text()
    if s.count(before) != count:
        raise ValueError(f'upstream patch anchor mismatch: {path}: {before[:80]!r} ({s.count(before)})')
    path.write_text(s.replace(before, after))


def patch(source):
    here = Path(__file__).parent
    lib = source/'fow_rust/src/lib.rs'
    shutil.copyfile(here/'cursor.rs', lib.with_name('bounded.rs'))
    replace(lib, '#[pymodule]', 'mod bounded;\n\n#[pymodule]')
    replace(lib, 'm.add_class::<PEnumState>()?;',
        'm.add_class::<PEnumState>()?;\n    m.add_class::<bounded::BoundedBelief>()?;')
    shutil.copyfile(here/'runtime.py', source/'src/fow_bounded.py')
    gt = source/'src/fow_chess/cfr/gt_cfr.py'
    replace(gt, 'from __future__ import annotations',
        'from __future__ import annotations\nimport fow_bounded as _bounded')
    replace(gt, 'def solve_multiroot_rust_tree(', '@_bounded.bounded_solve\ndef solve_multiroot_rust_tree(')
    replace(gt, '    selst = rng.getstate()[1]  # rng AFTER',
        '    eng = _bounded.wrap_eq(eng)\n    selst = rng.getstate()[1]  # rng AFTER')
    # Extract the existing readout verbatim. Snapshotting does not consume RNG
    # or update regrets. Final fixed-work readout remains the upstream code.
    text = gt.read_text()
    start = text.index('    sf_eval_ns = stockfish_eval.eval_wall_ns - sf_eval_ns_start', text.index('def solve_multiroot_rust_tree'))
    tail = text[start:]
    # This function is the last definition in the pinned file.
    closure = '    def _bounded_readout():\n' + ''.join('    '+line if line.strip() else line for line in tail.splitlines(keepends=True)) + '\n'
    text = text[:start] + '    return _bounded_readout()\n'
    marker = '    for t in range(iterations):'
    pos = text.index(marker, text.index('def solve_multiroot_rust_tree'))
    text = text[:pos] + closure + text[pos:]
    pos = text.index('        iters_completed += 1', text.index('def solve_multiroot_rust_tree'))
    end = pos + len('        iters_completed += 1')
    text = text[:end] + '''
        if _bounded.active():
            if iters_completed == 1 or iters_completed % 32 == 0:
                _bounded.checkpoint(_bounded_readout())
            if len(strategy_history) >= _bounded.MAX_HISTORY:
                break
''' + text[end:]
    gt.write_text(text)
    leaf = source/'src/fow_chess/cfr/leaf_eval_stockfish.py'
    replace(leaf, 'from __future__ import annotations',
        'from __future__ import annotations\nimport fow_bounded as _bounded')
    replace(leaf, '        self._leaf_depth = int(os.environ.get("FOW_SF_LEAF_DEPTH", "1"))',
        '        _bounded.STARTUP_STAGE("stockfish_spawned")\n        self.p.stdout = _bounded.DeadlineReader(self.p.stdout, self.p)\n        self._leaf_depth = int(os.environ.get("FOW_SF_LEAF_DEPTH", "1"))')
    replace(leaf, '        self._send("uci"); self._wait("uciok")',
        '        self._send("uci"); self._wait("uciok")\n        _bounded.STARTUP_STAGE("stockfish_uciok")')
    replace(leaf, '        self._send("isready"); self._wait("readyok")',
        '        self._send("isready"); self._wait("readyok")\n        _bounded.STARTUP_STAGE("stockfish_readyok")')
    replace(leaf, '        self._send(f"go depth {self._leaf_depth} movetime 500")',
        '        _bounded.check()\n        self.p.stdout.arm(.5)\n        self._send(f"go depth {self._leaf_depth} movetime 500")')
    for name in ('single_eval', 'children_eval'):
        replace(leaf, '    def '+name+'(', '    @_bounded.bounded_uci_request\n    def '+name+'(')
    # Engine guards execute in their original order; the adapter records final
    # policy/book output. Native proxy and UCI checks share the phase deadline.
    engine = source/'src/fow_chess/engine_v2.py'
    replace(engine, 'from __future__ import annotations',
        'from __future__ import annotations\nimport fow_bounded as _bounded')
    for expr in ('move = self._prefer_immediate_royal_capture(', 'move = self._catastrophe_prune('):
        # Insert at function call completion using AST rather than guessing args.
        import ast
        s = engine.read_text(); tree = ast.parse(s); lines = s.splitlines(keepends=True)
        matches = [n for n in ast.walk(tree) if isinstance(n,ast.Assign) and ast.get_source_segment(s,n).startswith(expr)]
        if len(matches)!=1: raise ValueError('guard patch anchor '+expr)
        n=matches[0]; lines.insert(n.end_lineno,'        _bounded.commit_stage('+repr(expr.split('self._')[1].split('(')[0])+', move)\n')
        engine.write_text(''.join(lines))

    # Bound pure-Python commit work, including board construction and SEE.
    # Preserve pinned code verbatim except cancellation checks and the atomic
    # wrapper. Generic upstream handlers must not swallow cancellation.
    for name in ('_commit_material_check', '_catastrophe_prune'):
        text = engine.read_text()
        start = text.index('    def '+name+'(')
        end = text.index('\n    def ', start+1)
        block = text[start:end]
        assert block.count('worlds = [_c.Board(f) for f in fens]') == 1
        block = block.replace('worlds = [_c.Board(f) for f in fens]',
            'worlds = [_c.Board(f) for f in _bounded.guard_iter(fens)]')
        assert block.count('                for w in worlds:') == 1
        block = block.replace('                for w in worlds:',
            '                for w in worlds:\n                    _bounded.guard_check()')
        assert block.count('        except Exception:') == 2  # push + outer guard
        # Match line indentation exactly: only the outer guard handler.
        block = block.replace('\n        except Exception:',
            '\n        except _bounded.BudgetExpired:\n            raise\n        except Exception:')
        text = text[:start]+'    @_bounded.bounded_guard\n'+block+text[end:]
        engine.write_text(text)
    # SEE is also used during search; guard_check is inert outside a guard.
    replace(gt, '    victim = board.piece_at(to_sq)',
        '    _bounded.guard_check()\n    victim = board.piece_at(to_sq)')
    replace(gt, '    for mv in after.generate_pseudo_legal_moves():',
        '    for mv in after.generate_pseudo_legal_moves():\n        _bounded.guard_check()')
    replace(gt, '    for sq in targets:',
        '    for sq in targets:\n        _bounded.guard_check()')


def main():
    out=Path(sys.argv[1]).absolute();out.mkdir(parents=True,exist_ok=False)
    archive=ROOT/'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
    if sha(archive)!='648761e3d8b7ca0186c1ce42545b53d16d6ec738b44ca40d8f2e09651dd4c0f7':
        raise ValueError('upstream archive changed')
    source=out/'source';source.mkdir();extract_regular(archive,source);patch(source)
    old=ROOT/'.build/misty-5ba2c31-v1'
    env=dict(os.environ,CARGO_HOME=str(old/'cargo'),RUSTUP_HOME=str(old/'rustup'),
        CARGO_BUILD_JOBS='2',RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',MALLOC_ARENA_MAX='2')
    venv=out/'venv';python=venv/'bin/python';uv=shutil.which('uv')
    subprocess.run([uv,'venv','--python',str(old/'venv/bin/python'),str(venv)],env=env,check=True)
    subprocess.run([uv,'pip','install','--python',str(python),'-r',str(source/'requirements.lock'),
        '-e',str(source),'maturin==1.15.0'],env=env,check=True)
    env['VIRTUAL_ENV']=str(venv);env['PATH']=str(venv/'bin')+os.pathsep+str(old/'cargo/bin')+os.pathsep+env['PATH']
    subprocess.run([str(venv/'bin/maturin'),'develop','--release','--locked'],cwd=source/'fow_rust',env=env,check=True)
    sf=old/'stockfish-release/stockfish/stockfish-ubuntu-x86-64-avx2'
    modules=json.loads(subprocess.check_output([str(python),'-c',
        'import fow_rust,json;from pathlib import Path;print(json.dumps([str(p) for p in Path(fow_rust.__file__).parent.glob("*.so")]))'],text=True))
    locked=[archive,sf,*map(Path,modules),*sorted(Path(__file__).parent.glob('*.py')),*sorted(Path(__file__).parent.glob('*.rs'))]
    locked.extend(p for p in source.rglob('*') if p.is_file() and not any(x in p.parts for x in ('target','__pycache__')) and '.egg-info' not in str(p))
    manifest=dict(python=str(python),stockfish=str(sf),source=str(source),upstreamCommit='5ba2c31e52868ba79e34e3eb2e042e14847ab4a9',
        expectedFilesSha256={str(p.relative_to(ROOT)):sha(p) for p in locked},
        rustVersion=subprocess.check_output([str(old/'cargo/bin/rustc'),'--version'],env=env,text=True).strip())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest),flush=True)


if __name__=='__main__':main()
