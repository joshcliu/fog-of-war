"""Deterministic late-commit fault on private prefixes; never scored games."""
import argparse
import importlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--package', required=True)
    parser.add_argument('--stockfish', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    module = importlib.import_module(args.package+'.adapter')
    module.configure(args.stockfish)
    import chess
    import fow_bounded as runtime
    results = []
    for spec in plan['faultCases']:
        case = json.loads((ROOT/spec['path']).read_text())
        for where in ('prefer_immediate_royal_capture', 'catastrophe_prune'):
            controller = module.Controller(case['side']=='white', plan['diagnosticSeed'])
            original = runtime.commit_stage
            fault = {}
            try:
                for ply, event in enumerate(case['events']):
                    if event['kind']=='own':
                        controller.own = chess.Move.from_uci(event['ownMove'])
                    controller.accept([event['observation']])
                    if ply < spec['ply']:
                        controller.enum.advance(time.monotonic()+.24)
                def expire(name, move):
                    if name==where and not fault:
                        fault.update(stage=name, move=move.uci())
                        runtime.CURRENT.deadline = time.monotonic()-.001
                    return original(name, move)
                runtime.commit_stage = expire
                move, row = controller.play([], 180., 2., fixed_iterations=8)
                assert fault, 'Fault site was not reached'
                assert move in controller.history.legal_moves()
                row.update(case=case['id'], injectedFault=fault)
                results.append(row)
            finally:
                runtime.commit_stage = original
                controller.close()
    with args.output.open('x') as stream:
        json.dump(results, stream, indent=2)


if __name__=='__main__':
    main()
