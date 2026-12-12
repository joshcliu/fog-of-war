"""Restore the checked decision's evidence together with its move on expiry."""
from pathlib import Path
from benchmarks.opponent_slip.native import replace


RESTORE='''

def restore_checked_decision():
    from copy import deepcopy
    turn = CURRENT
    kept = turn.fully_checked_decision
    if (kept['endpoint'], kept['digest']) != (turn.endpoint, turn.digest):
        raise ValueError('stale complete decision')
    if kept['move'] not in turn.legal_moves:
        raise ValueError('checked decision no longer privately legal')
    turn.king_guard = deepcopy(kept['king_guard'])
    turn.used_checked_checkpoint = True
    # Keep the abandoned-stage records too, but mark the actual publication.
    # No deadline-sensitive search or guard work occurs here.
    stage = 'fully_checked_checkpoint'
    turn.commits.append((stage, kept['move'].uci()))
    remember_move(kept['move'], stage)
    return kept['move']
'''


def patch(source: Path):
    runtime=source/'src/fow_bounded.py'
    code=runtime.read_text()
    code=replace(code,"""        kept = CURRENT.fully_checked_decision
        if (kept['endpoint'],kept['digest']) != (CURRENT.endpoint,CURRENT.digest):
            raise ValueError('stale complete decision')
        CURRENT.used_checked_checkpoint = True
        return kept['move']""",'        return restore_checked_decision()')
    code=replace(code,"""        kept = turn.fully_checked_decision
        if (kept['endpoint'],kept['digest']) != (turn.endpoint,turn.digest):
            raise ValueError('stale complete decision')
        move = kept['move']
        turn.king_guard = deepcopy(kept['king_guard'])
        turn.used_checked_checkpoint = True""",'        move = restore_checked_decision()')
    compile(code+RESTORE,str(runtime),'exec')
    runtime.write_text(code+RESTORE)
