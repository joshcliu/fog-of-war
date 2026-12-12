"""Two fixed synthetic private-observation pairs; no arena decisions or games."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import time
from typing import Any
import zipfile

ROOT = Path(__file__).resolve().parents[2]
plan_path = ROOT / 'benchmarks/plans/macos-arena-v3-en-passant-2026-11-05-v1.json'
plan = json.loads(plan_path.read_text())
out = ROOT / plan['output']
out.mkdir(exist_ok=False)
(out / 'protocol.json').write_text(json.dumps(plan, indent=2) + '\n')
start = time.monotonic()
result = {'passed': False, 'newGames': 0, 'strengthEvidence': False,
          'exactArenaReproduction': False, 'cases': []}

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

try:
    for path, digest in plan['hashes'].items():
        assert sha(ROOT / path) == digest, path
    sys.path[:0] = [str(ROOT / plan['nativeImport']), str(ROOT / 'vendor/mit-starter')]
    import chess
    import fow_rust
    from referee import FowBoard, observation, fow_moves
    with zipfile.ZipFile(ROOT / plan['archive']) as archive:
        source = archive.read('correctness/source/src/fow_chess/rules.py').decode()
    cls = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == 'ChessRules')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'root_fen')
    scope = {'Any': Any}
    exec(compile(ast.Module(body=[method], type_ignores=[]), '<archived ChessRules.root_fen>', 'exec'), scope)
    serializer = lambda b: scope['root_fen'](None, b)
    result.update(python=sys.version, chess=chess.__version__, native=fow_rust.fow_rust.__file__,
                  archiveRootFenMethod=ast.unparse(method),
                  interpretation='Synthetic regression using exact archived serializer and separately frozen Mac native counterfactual/private-castling implementation; arena root samples unavailable.')

    def move_names(board):
        return sorted(m.uci() for m in fow_moves(FowBoard(board.fen(en_passant='fen'))))

    for case in plan['cases']:
        boards = [FowBoard(fen) for fen in case['fens']]
        if case['mirror']:
            boards = [b.mirror() for b in boards]
        side = boards[0].turn
        original_fens = [b.fen(en_passant='xfen') for b in boards]
        private = [observation(b, side) for b in boards]
        legal = [move_names(b) for b in boards]
        assert private[0] == private[1]
        assert legal[0] == legal[1]
        assert all(not b.is_check() for b in boards)
        row = {'id': case['id'], 'seed': case['seed'], 'privateObservation': private[0],
               'sameOriginalObservation': True, 'sameOriginalFogMoves': True,
               'originalFens': original_fens, 'originalMoves': legal[0], 'variants': {}}
        for name, convert in [('released', serializer), ('xfen_control', lambda b: b.fen(en_passant='xfen'))]:
            fens = [convert(b) for b in boards]
            roundtrip = [FowBoard(fen) for fen in fens]
            state = random.Random(case['seed']).getstate()[1]
            eng = fow_rust.EqEngine(list(state[:624]), state[624])
            eng.set_private_castling(True)
            roots = [eng.add_root_from_fen(fen) for fen in fens]
            native_moves = []
            for rid in roots:
                eng.expand_node(rid, side)
                keys, children = eng.node_children(rid)
                native_moves.append(sorted(chess.Move(k & 63, (k >> 6) & 63, (k >> 12) & 15 or None).uci() for k in keys))
            assert native_moves == [move_names(b) for b in roundtrip]
            exception = None
            try:
                eng.equilibrium_pass_reach_weighted(roots, side, [1.0, 1.0])
            except ValueError as error:
                exception = str(error)
            row['variants'][name] = {
                'rootFens': fens, 'rootInfosets': [eng.node_infoset(r) for r in roots],
                'nativeMoves': native_moves, 'exception': exception,
                'roundtripObservationPreserved': [observation(b, side) == private[i] for i, b in enumerate(roundtrip)],
                'movesLost': [sorted(set(legal[i]) - set(native_moves[i])) for i in range(2)],
            }
        result['cases'].append(row)
        old, fixed = row['variants']['released'], row['variants']['xfen_control']
        assert old['exception'] == 'inconsistent owner/actions in information set 0'
        assert old['rootInfosets'] == [0, 0]
        assert sum(map(len, old['movesLost'])) == 1
        assert fixed['exception'] is None
        assert fixed['roundtripObservationPreserved'] == [True, True]
        assert fixed['nativeMoves'] == legal
    result['passed'] = True
finally:
    result['elapsedSeconds'] = time.monotonic() - start
    result['completedAt'] = datetime.now(timezone.utc).isoformat()
    result['protocolSha256'] = sha(plan_path)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'passed': result['passed'], 'cases': len(result['cases']),
                      'seconds': result['elapsedSeconds'], 'output': str(out)}))
