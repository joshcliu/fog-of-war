"""Python-only isolated hook after the first completed policy checkpoint."""
from pathlib import Path
import shutil
from benchmarks.misty_counterfactual_repair.build import replace_once

ROOT=Path(__file__).resolve().parents[2]


def prepare(plan):
    source=ROOT/plan['build']/'source'
    source.parent.mkdir(parents=True,exist_ok=False)
    shutil.copytree(ROOT/plan['baseSource'],source,ignore=shutil.ignore_patterns('__pycache__','target'))
    file=source/'src/fow_chess/cfr/gt_cfr.py';text=file.read_text()
    text=replace_once(text,'_CERTIFIED_DRAW_HOOK = None\n',
                     '_CERTIFIED_DRAW_HOOK = None\n_CERTIFIED_DRAW_PREFILL = None\n')
    text=replace_once(text,
        '                _bounded.checkpoint(_bounded_readout())\n'
        '            if len(strategy_history) >= _bounded.MAX_HISTORY:\n',
        '                _bounded.checkpoint(_bounded_readout())\n'
        '            if iters_completed == 1 and iters_completed < iterations and _CERTIFIED_DRAW_PREFILL is not None:\n'
        '                _t0 = time.monotonic_ns()\n'
        '                for index, added, expansions in _CERTIFIED_DRAW_PREFILL(eng, root_ids, stockfish_eval, perspective, rules, persp_white):\n'
        '                    root_sizes[index] += added\n'
        '                    expansions_done += expansions\n'
        '                expand_ns += time.monotonic_ns() - _t0\n'
        '            if len(strategy_history) >= _bounded.MAX_HISTORY:\n')
    file.write_text(text)
    return ['src/fow_chess/cfr/gt_cfr.py']
