"""Worker fast85, second part: the see term (FOW_LEAF_SEE) can be switched on late in the game.

  python see_gate_install.py WORKER_DIR [--check]

Applied after recipe_gate_install.py. Edits brain.cpp only; changes nothing unless FOW_LEAF_SEE_AFTER is set
together with FOW_LEAF_SEE.

Why. The belief wears out as a game goes on (decision_bench/belief_by_ply.py on 1,000 games each, 2026-12-09):
from ply 41 the median belief sits at the 100,000-board cap, 73% of our searches at plies 41 to 50 and 87% at
plies 81 to 100 run on a trimmed belief, and the weight of the true board against an even share falls from 37
at plies 21 to 40 to 7 at 51 to 60 and 3 past ply 80. The owner asked (2026-12-09) whether behaviour should
change after ply 50 for that reason. FOW_LEAF_SEE=s has been in the worker since v8: s is added to a leaf's value
for every square we see beyond the number the opponent sees. Seeing squares is what removes boards from the
belief. It was only ever played from move one, against v7 and v8, where it also moves the opening.

What. FOW_LEAF_SEE_AFTER=n (0, the default: the term applies from the first move as before). In searches for our
moves 1 to n the term is off; from our move n+1 on FOW_LEAF_SEE applies.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const size_t hide_after=size_t(setting("FOW_LEAF_HIDE_AFTER",0.));\n',
     '        const size_t hide_after=size_t(setting("FOW_LEAF_HIDE_AFTER",0.));\n'
     '        // fast85 (fast_eval/see_gate_install.py): FOW_LEAF_SEE_AFTER=n applies the see term only from our move n+1 on.\n'
     '        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));\n', 1),
    ('bot->search->leaf_see=leaf_see;', 'bot->search->leaf_see=size_t(seq)>see_after?leaf_see:0.;', 1),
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
    print('fast85 see-gate edits written')


if __name__ == '__main__':
    main()
