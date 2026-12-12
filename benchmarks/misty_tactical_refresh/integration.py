"""Prepared source overlay. Native primitive/build ownership remains separate."""
from hashlib import sha256
from pathlib import Path

from benchmarks.misty_issue_combination.controlled_growth import SOURCE_HASHES,prepare_texts


def prepare(source):
    """One common default-off A/B source, extracted from the exact frozen parent."""
    source=Path(source)
    texts=prepare_texts(source)
    runtime='src/fow_bounded.py';solver='src/fow_chess/cfr/gt_cfr.py'
    def once(name,old,new):
        if texts[name].count(old)!=1:raise ValueError('Tactical source anchor changed: '+old[:60])
        texts[name]=texts[name].replace(old,new)
    once(runtime,'def checkpoint(solution):\n    if CURRENT is not None:',
        'def checkpoint(solution):\n'
        '    if (CURRENT is not None and getattr(CURRENT, "issue16_ready_at", 0) > solution.iterations):\n'
        '        return\n'
        '    if CURRENT is not None:')
    texts[runtime]+='''

ISSUE16_TACTICAL_REFRESH = False

def issue16_refresh(*args):
    if not ISSUE16_TACTICAL_REFRESH:
        return
    from benchmarks.misty_tactical_refresh.runtime import maybe_refresh
    return maybe_refresh(*args)

def issue16_readout(solution):
    if not ISSUE16_TACTICAL_REFRESH:
        return solution
    from benchmarks.misty_tactical_refresh.runtime import readout
    return readout(solution)
'''
    prefix,native=texts[solver].split('def solve_multiroot_rust_tree(',1)
    old='''            if iters_completed == 1 or iters_completed % 32 == 0:
                _bounded.checkpoint(_bounded_readout())'''
    new='''            if (iters_completed == 1 or iters_completed % 32 == 0
                    or iters_completed == getattr(_bounded.CURRENT, 'issue16_ready_at', -1)):
                _bounded.checkpoint(_bounded.issue16_readout(_bounded_readout()))
            if iters_completed == 1 and _bounded.ISSUE16_TACTICAL_REFRESH:
                _bounded.issue16_refresh(eng, root_ids, stockfish_eval, perspective, rules, iters_completed)'''
    if native.count(old)!=1:raise ValueError('Native checkpoint anchor changed')
    native=native.replace(old,new)
    if native.count('    return _bounded_readout()')!=1:raise ValueError('Native return anchor changed')
    native=native.replace('    return _bounded_readout()','    return _bounded.issue16_readout(_bounded_readout())')
    texts[solver]=prefix+'def solve_multiroot_rust_tree('+native
    return texts


def patch_copy(source):
    source=Path(source);texts=prepare(source)
    for path,text in texts.items():(source/path).write_text(text)
    return {path:sha256(text.encode()).hexdigest() for path,text in texts.items()}
