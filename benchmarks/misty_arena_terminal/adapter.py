"""Default-off arena-terminal arm; both arms share compact decision telemetry."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--arena-terminal', action='store_true')
    args, rest = parser.parse_known_args()
    from benchmarks.misty_resolve_throughout import configuration
    original = configuration.configure
    def configure(stockfish, enabled=False):
        result = original(stockfish, enabled=enabled)
        os.environ['FOW_EQ_ARENA_TERMINAL'] = '1' if args.arena_terminal else '0'
        return result
    configuration.configure = configure
    from benchmarks.misty_idle_budget import policy
    parent = policy.Controller
    class Controller(parent):
        def __init__(self, side, seed, stage=None):
            super().__init__(side, seed, stage)
            print('FOWSTART '+json.dumps(dict(seed=seed, side='w' if side else 'b',
                arenaTerminal=args.arena_terminal), separators=(',', ':')), file=sys.stderr, flush=True)

        def play(self, *pargs, **kwargs):
            move, row = super().play(*pargs, **kwargs)
            row['arenaTerminal'] = os.environ.get('FOW_EQ_ARENA_TERMINAL') == '1'
            assert row['arenaTerminal'] == args.arena_terminal
            # No private FENs or files; this survives the arena's bounded stderr
            # tail and distinguishes actual fallback from a move signature.
            record = dict(p=row.get('ply'), m=row.get('move'), s=row.get('source'),
                w=row.get('currentWorlds'), c=row.get('enumerationComplete'),
                t=row.get('truncated'), i=row.get('iterations'), n=row.get('treeNodes'),
                r=len(row.get('roots', [])), a=int(row['arenaTerminal']),
                ms=round(1000*row.get('decisionSeconds', 0)), e=bool(row.get('error')))
            print('FOWD '+json.dumps(record, separators=(',', ':')), file=sys.stderr, flush=True)
            return move, row
    policy.Controller = Controller
    from benchmarks.misty_seed_once import adapter
    sys.argv = [adapter.__file__, *rest]
    adapter.main()


if __name__ == '__main__':
    main()
