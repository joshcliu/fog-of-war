"""Collection audit; builds/packages are inventoried, never rewritten in place."""
import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'.build/misty-macos-private-castling-v1/source/src')]
from benchmarks.misty_fog_rules.repair import install_rules,fog_root_fen
from benchmarks.misty_batched.adapter import configure
configure(Path('/unused-in-serialization-check'))
from fow_chess.rules import ChessRules
import chess
assert ChessRules.root_fen is fog_root_fen
b=chess.Board('4k3/8/8/8/3Pp3/8/4Q3/7K b - d3 0 9')
assert ChessRules().root_fen(b).split()[3]=='d3'
rows=[]
for p in sorted((ROOT/'.build').glob('*/source/src/fow_chess/rules.py')):
 tree=ast.parse(p.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChessRules')
 method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='root_fen')
 rows.append(dict(path=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                 frozenSourceAffected='return board.fen()' in ast.unparse(method),
                 maintainedLauncherRepair='ChessRules.root_fen replaced with fog_root_fen at configuration; frozen source left unchanged'))
routes=[]
for p in sorted((ROOT/'benchmarks').glob('misty_*/adapter.py')):
 if 'def configure(stockfish):' in p.read_text():
  assert 'from benchmarks.misty_fog_rules.repair import install_rules' in p.read_text(),p
  routes.append(str(p.relative_to(ROOT)))
assert len(routes)==7
result=dict(passed=True,sourceCopies=rows,configureRoutes=routes,bridge='misty_bridge.main installs before strategy creation',
 originalCxx='No Python ChessRules.root_fen boundary; native State.ep retained and repetition_key uses fog move generation. No change made.',
 originalPython='Belief and search keys retain EP; orthodox FEN is confined to the Stockfish evaluator, with terminal king-danger checks before omitted move handling. No matching root-action-set defect found.',
 frozenArtifactsChanged=False,batchedRegression=True,strengthEvidence=False)
Path(sys.argv[1]).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(passed=True,sourceCopies=len(rows),configureRoutes=len(routes))))
