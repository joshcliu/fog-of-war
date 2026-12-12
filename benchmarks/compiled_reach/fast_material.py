"""Exact chess fallback seeding without a child FEN round trip per move."""
from copy import copy
import hashlib
import json
from zipfile import ZipFile
from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import ROOT, sha, unpack

LABEL = 'Fogitos Memory Growth 128 RC4'
PARENT_LABEL = 'Fogitos Bounded Initialization 128 RC3'
ARCHIVE = 'fogitos-memory-growth-128-rc4.zip'
PARENT_ARCHIVE = 'fogitos-bounded-initialization-128-rc3.zip'

RUNTIME = '''

ENABLE_FAST_MATERIAL = False

def fast_material_child(parent, move, perspective):
    import math
    from fow_chess.cfr import leaf_eval
    from fow_chess.evaluator import _PIECE_VALUES
    child = parent.copy(stack=False)
    child.push(move)
    if leaf_eval.king_aware_leaf_enabled():
        value = leaf_eval.king_capture_imminent(child, perspective)
        if value is not None:
            return value
    # Same integer material sum and normalization as material_leaf_eval.
    # Occupancy bit counts avoid constructing a Piece object for every square.
    cp = sum(((child.pieces_mask(role, perspective)).bit_count()
              - (child.pieces_mask(role, not perspective)).bit_count()) * weight
             for role, weight in _PIECE_VALUES.items())
    return math.tanh(float(cp) / leaf_eval.tanh_scale_cp())
'''

def patch_source(source):
    p = source/'src/fow_bounded.py'; s = p.read_text()
    assert 'ENABLE_FAST_MATERIAL' not in s
    s = replace(s, 'def finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white):',
        'def finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white, parent_board=None):')
    old = '                value = rules.material_leaf_eval(rules.board_from_fen(raw.node_fen(cid)), perspective)'
    new = '''                if ENABLE_FAST_MATERIAL:
                    import chess
                    if parent_board is None:
                        parent_board = rules.board_from_fen(raw.node_fen(node_id))
                    if isinstance(parent_board, chess.Board):
                        value = fast_material_child(parent_board, move, perspective)
                    else:
                        value = rules.material_leaf_eval(rules.board_from_fen(raw.node_fen(cid)), perspective)
                else:
                    value = rules.material_leaf_eval(rules.board_from_fen(raw.node_fen(cid)), perspective)'''
    s = replace(s, old, new)
    s = replace(s, '    count = finish_expansion(eng, rid, values, perspective, rules, persp_white)',
        '    count = finish_expansion(eng, rid, values, perspective, rules, persp_white, board)')
    s += RUNTIME
    compile(s, str(p), 'exec'); p.write_text(s)
    p = source/'src/fow_chess/cfr/gt_cfr.py'; s = p.read_text()
    s = replace(s, 'return _bounded.finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white)',
        'return _bounded.finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white, board)')
    compile(s, str(p), 'exec'); p.write_text(s)

def build(base, source, out, memory=True):
    label = LABEL if memory else PARENT_LABEL
    archive = out/(ARCHIVE if memory else PARENT_ARCHIVE)
    with ZipFile(base) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        changes = {f'correctness/source/src/{n}': (source/'src'/n).read_bytes()
                   for n in ('fow_bounded.py', 'fow_chess/cfr/gt_cfr.py')}
        name = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        s = src.read(name).decode()
        if not memory:
            s = replace(s, '        fow_bounded.ENABLE_MEMORY_GROWTH = True',
                        '        fow_bounded.ENABLE_MEMORY_GROWTH = False')
        changes[name] = replace(s, '        fow_bounded.ENABLE_BOOTSTRAP_BLUEPRINT = True',
            '        fow_bounded.ENABLE_BOOTSTRAP_BLUEPRINT = True\n        fow_bounded.ENABLE_FAST_MATERIAL = True').encode()
        name = 'benchmarks/misty_deadline_contract/adapter.py'
        changes[name] = replace(src.read(name).decode(), "        row['bootstrapBlueprint']",
            "        row['fastMaterial'] = runtime.ENABLE_FAST_MATERIAL\n        row['bootstrapBlueprint']").encode()
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], label).encode()
        for name, blob in changes.items():
            compile(blob, name, 'exec')
            manifest['files'][name] = dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
        manifest.update(candidate=label, baseArchiveSha256=sha(base), memoryGrowth=memory,
                        fastMaterial=True, experimental=True, arenaValidated=False)
        changes['package-manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
        for e in src.infolist(): dst.writestr(copy(e), changes.get(e.filename, src.read(e)))
    with ZipFile(base) as old, ZipFile(archive) as new:
        assert old.namelist() == new.namelist()
        assert {n for n in old.namelist() if old.read(n) != new.read(n)} == set(changes)
        assert all(old.read(n) == new.read(n) for n in old.namelist()
                   if n.endswith('.so') or n.endswith('/stockfish'))
    unpack(archive, out/'package', sha(archive))
    return dict(archive=str(archive.relative_to(ROOT)), sha256=sha(archive), label=label,
                nativeAndEvaluatorUnchanged=True, changedFiles=sorted(changes))
