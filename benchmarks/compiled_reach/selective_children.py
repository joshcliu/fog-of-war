"""Build an opt-in RC4 descendant that buys fewer Stockfish PVs below the root."""
from copy import copy
import hashlib
import json
from zipfile import ZipFile

from benchmarks.opponent_slip.native import replace
from benchmarks.search_value_checkpoint.package import index
from benchmarks.submission_composition.study import sha, unpack

LABEL = 'Fogitos Selective Children RC1'
ARCHIVE = 'fogitos-selective-children-rc1.zip'

# The UCI client already supports an arbitrary MultiPV count. The ordinary
# root path, engine binary, depth, and native expansion stay byte-for-byte intact.
TAIL = '''
        if partial:
            legal = set(board.legal_moves)
            if not out.keys() <= legal or any(not math.isfinite(v) for v in out.values()):
                raise ValueError('invalid selective Stockfish response')
            if len(out) != requested:
                # No complete ranked frontier. Retain landed scores, and let
                # the original native transaction seed all others normally.
                self.selective_short += 1
                return out
            sign = 1.0 if board.turn == perspective else -1.0
            # Resolve score ties deterministically without relying on UCI arrival order.
            boundary = min(out, key=lambda m: (sign * out[m], m.uci()))
            boundary_score = sign * out[boundary]
            boundary_material = sign * _bounded.fast_material_child(board, boundary, perspective)
            for move in legal.difference(out):
                material = sign * _bounded.fast_material_child(board, move, perspective)
                estimate = boundary_score + min(0., material - boundary_material)
                out[move] = sign * max(-1., estimate)
            self.selective_filled += len(legal) - requested
'''


def build(base, out):
    archive = out/ARCHIVE
    with ZipFile(base) as src, ZipFile(archive, 'x') as dst:
        manifest = index(src)
        changes = {}
        prefix = 'correctness/source/src/'
        leaf = prefix+'fow_chess/cfr/leaf_eval_stockfish.py'
        s = src.read(leaf).decode()
        s = replace(s, '        self.children_cache_misses = 0', '''        self.children_cache_misses = 0
        self.selective_queries = self.selective_filled = self.selective_short = 0''')
        s = replace(s, '''    def evaluate_children(
        self,
        board: chess.Board,
        perspective: chess.Color,
    )''','''    def evaluate_children(
        self,
        board: chess.Board,
        perspective: chess.Color,
        selective: bool = False,
    )''')
        s = replace(s, 'return self._evaluate_children(board, perspective)', 'return self._evaluate_children(board, perspective, selective)')
        s = replace(s, '''    def _evaluate_children(
        self,
        board: chess.Board,
        perspective: chess.Color,
    )''','''    def _evaluate_children(
        self,
        board: chess.Board,
        perspective: chess.Color,
        selective: bool = False,
    )''')
        s = replace(s, '        self.children_cache_misses += 1', '''        requested = math.isqrt(n_moves - 1) + 1 if selective else n_moves
        partial = requested < n_moves
        if partial:
            cache_key = (*cache_key, requested)
            cached = self._children_cache.get(cache_key)
            if cached is not None:
                self._children_cache.move_to_end(cache_key)
                self.children_cache_hits += 1
                return cached
            self.selective_queries += 1
        self.children_cache_misses += 1''')
        s = replace(s, 'fen_board.fen(en_passant="fen"), n_moves)', 'fen_board.fen(en_passant="fen"), requested)')
        s = replace(s, '                    multipv=n_moves,', '                    multipv=requested,')
        s = replace(s, '        self._children_cache[cache_key] = out', TAIL+'        self._children_cache[cache_key] = out')
        changes[leaf] = s
        name = prefix+'fow_bounded.py'
        changes[name] = replace(src.read(name).decode(),'ENABLE_FAST_MATERIAL = False','ENABLE_FAST_MATERIAL = False\nENABLE_SELECTIVE_CHILDREN = False')
        name = prefix+'fow_chess/cfr/gt_cfr.py'
        changes[name] = replace(src.read(name).decode(),
            'child_evals = (stockfish_eval.evaluate_children(board, perspective)\n                       if rules.is_search_valid(board) else {})',
            '''child_evals = {}
        if rules.is_search_valid(board):
            if _bounded.ENABLE_SELECTIVE_CHILDREN:
                child_evals = stockfish_eval.evaluate_children(board, perspective, selective=True)
            else:
                child_evals = stockfish_eval.evaluate_children(board, perspective)''')
        name = 'benchmarks/misty_catastrophe_shortcircuit/policy.py'
        changes[name] = replace(src.read(name).decode(), '        fow_bounded.ENABLE_FAST_MATERIAL = True',
            '        fow_bounded.ENABLE_FAST_MATERIAL = True\n        fow_bounded.ENABLE_SELECTIVE_CHILDREN = True')
        name = 'benchmarks/misty_deadline_contract/adapter.py'
        changes[name] = replace(src.read(name).decode(), "        row['fastMaterial'] =", """        evaluator = self.strategy._engine._stockfish
        row['selectiveChildren'] = dict(enabled=runtime.ENABLE_SELECTIVE_CHILDREN,
            lifetimeQueries=evaluator.selective_queries, lifetimeFilled=evaluator.selective_filled,
            lifetimeShort=evaluator.selective_short)
        row['fastMaterial'] =""")
        changes['launch.py'] = replace(src.read('launch.py').decode(), manifest['candidate'], LABEL)
        for name, source in changes.items():
            compile(source,name,'exec')
            blob=source.encode()
            changes[name]=blob
            manifest['files'][name] = dict(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
        manifest.update(candidate=LABEL, baseArchiveSha256=sha(base), selectiveChildren=True, experimental=True, arenaValidated=False)
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for entry in src.infolist():
            dst.writestr(copy(entry),changes[entry.filename] if entry.filename in changes else src.read(entry))
    unpack(archive,out/'package',sha(archive))
    return dict(label=LABEL, sha256=sha(archive), changedFiles=sorted(changes))
