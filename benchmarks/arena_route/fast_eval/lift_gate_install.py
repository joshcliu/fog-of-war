"""Worker fast86: the truth-lift what-if (FOW_TRUTH_LIFT) can be limited to a part of the game.

  python lift_gate_install.py WORKER_DIR [--check]

Applied after see_gate_install.py. Edits brain.cpp only; changes nothing unless FOW_TRUTH_LIFT is set, and
FOW_TRUTH_LIFT is a what-if that needs the runner's truth file: never for a release.

Why. The owner asked (2026-12-09) whether it is worth changing our behaviour after ply 50 because the belief
wears out in long games. Measured on our own side (runs/v12-late-def, 2026-12-10): the true board's weight
against an even share falls from a median of 97 at plies 21 to 40 to 13 at plies 51 to 60 and 3 past ply 100.
Two behaviours switched on at our move 26 (a see term, the root recipe) gained nothing. The what-if of
2026-12-05 showed that the true board's weight at the root draw is worth points over a whole game (times 3:
+9.5, times 10: +15.3 against v11). Not known: in which part of the game those points are earned, which is the
ceiling for any work on the late belief.

What. FOW_TRUTH_LIFT_AFTER=n (default 0): the lift applies only from our move n+1 on. FOW_TRUTH_LIFT_UNTIL=n
(default 0 = no end): the lift applies only up to our move n. Outside the window the lift is 1 and the worker
only measures where the true board stands, as with FOW_TRUTH_SHARE=0.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));\n',
     '        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));\n'
     '        // fast86 (fast_eval/lift_gate_install.py): the truth-lift what-if only inside a window of our moves.\n'
     '        const size_t lift_after=size_t(setting("FOW_TRUTH_LIFT_AFTER",0.)),lift_until=size_t(setting("FOW_TRUTH_LIFT_UNTIL",0.));\n', 1),
    ('bot->search->truth_lift=truth_lift;',
     'bot->search->truth_lift=(size_t(seq)>lift_after&&(lift_until==0||size_t(seq)<=lift_until))?truth_lift:1.;', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    text = (native / 'brain.cpp').read_text()
    bad = 0
    for old, new, count in BRAIN:
        if text.count(old) != count:
            bad += 1
            print(f'brain.cpp: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'brain.cpp').write_text(text)
    print('fast86 lift-gate edits written')


if __name__ == '__main__':
    main()
