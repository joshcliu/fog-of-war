#!/usr/bin/env python3
"""Build Stockfish 14 from the sources shipped in the frozen v7 package, with one added command.

  build_stockfish.py WORKSPACE [ARCH] [FOLDER]   # expects WORKSPACE/v7-stock; writes WORKSPACE/FOLDER/src/stockfish
                                                 # defaults: x86-64-modern, sf-fast

v7 values the children of a position with `go depth 1` at MultiPV 256. At depth 1 Stockfish
re-searches the remaining root moves once per reported line, so the cost grows with the square of
the number of moves (about 470 microseconds per position on Sketch5). The added command

    evalmoves            full-window quiescence search after each legal move (what depth 1 reports)
    evalmoves static     static evaluation after each legal move (quiescence only when in check)

makes one pass over the move list and prints the same `info ... score ... pv <move>` lines followed
by `bestmove 0000`, so the worker's parser is unchanged. Every other command behaves as before.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

EDITS = {
    'src/search.h': [
        ('void init();\nvoid clear();',
         'void init();\nvoid clear();\nvoid eval_moves(Position& pos, bool quiesce);'),
    ],
    'src/uci.cpp': [
        ('      else if (token == "eval")     trace_eval(pos);',
         '      else if (token == "eval")     trace_eval(pos);\n'
         '      else if (token == "evalmoves")\n'
         '      {\n'
         '          std::string mode;\n'
         '          is >> mode;\n'
         '          Search::eval_moves(pos, mode != "static");\n'
         '      }'),
    ],
}
FUNCTION = r'''
/// Search::eval_moves() prints the value after every legal move from the mover's point of view:
/// a full-window quiescence search, which is what a depth-1 search reports for that move, or the
/// static evaluation. It makes one pass over the move list.

void Search::eval_moves(Position& pos, bool quiesce) {

  Thread* thisThread = pos.this_thread();
  Stack stack[MAX_PLY+10], *ss = stack+7;
  Move pv[MAX_PLY+1], childPv[MAX_PLY+1];

  std::memset(ss-7, 0, 10 * sizeof(Stack));
  for (int i = 7; i > 0; i--)
      (ss-i)->continuationHistory = &thisThread->continuationHistory[0][0][NO_PIECE][0];
  for (int i = 0; i <= MAX_PLY + 2; ++i)
      (ss+i)->ply = i;
  ss->pv = pv;
  (ss+1)->pv = childPv;     // a PV-node quiescence search writes its line here
  ss->inCheck = pos.checkers();

  std::ostringstream out;
  for (const auto& m : MoveList<LEGAL>(pos))
  {
      StateInfo st;
      ss->currentMove = m;
      ss->continuationHistory = &thisThread->continuationHistory[ss->inCheck]
                                                                [pos.capture_or_promotion(m)]
                                                                [pos.moved_piece(m)]
                                                                [to_sq(m)];
      pos.do_move(m, st);
      Value v = quiesce || pos.checkers() ? -qsearch<PV>(pos, ss+1, -VALUE_INFINITE, VALUE_INFINITE)
                                          : -evaluate(pos);
      pos.undo_move(m);
      out << "info depth 1 score " << UCI::value(v) << " pv " << UCI::move(m, pos.is_chess960()) << "\n";
  }
  sync_cout << out.str() << "bestmove 0000" << sync_endl;
}
'''
ANCHOR = '/// MainThread::check_time() is used to print debug info and, more importantly,'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    stock, target = work / 'v7-stock', work / (sys.argv[3] if len(sys.argv) > 3 else 'sf-fast')
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    target.mkdir()
    with tarfile.open(stock / 'sources/stockfish14/stockfish14-sources.tar.gz') as bundle:
        bundle.extractall(target)
    shutil.copy(stock / 'sources/stockfish14/Makefile', target / 'src/Makefile')
    net = next((stock / 'sources/stockfish14').glob('nn-*.nnue'))
    shutil.copy(net, target / 'src' / net.name)
    for name, edits in EDITS.items():
        path = target / name
        text = path.read_text()
        for old, new in edits:
            if text.count(old) != 1:
                raise SystemExit(f'{name} does not contain exactly one: {old!r}')
            text = text.replace(old, new)
        path.write_text(text)
    search = target / 'src/search.cpp'
    text = search.read_text()
    if text.count(ANCHOR) != 1:
        raise SystemExit('search.cpp does not contain the expected anchor')
    search.write_text(text.replace(ANCHOR, FUNCTION.lstrip('\n') + '\n\n' + ANCHOR))
    arch = sys.argv[2] if len(sys.argv) > 2 else 'x86-64-modern'
    subprocess.run(['make', '-j', '8', 'build', f'ARCH={arch}', 'COMP=gcc'], cwd=target / 'src', check=True,
                   stdout=subprocess.DEVNULL)
    binary = target / 'src/stockfish'
    record = dict(arch=arch, stockEngine=sha(stock / 'bin/stockfish14'), engine=sha(binary),
                  sources={name: sha(target / name) for name in (*EDITS, 'src/search.cpp')})
    (work / f'{target.name}.prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
