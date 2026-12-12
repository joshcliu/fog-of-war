"""Worker fast85: the root recipe (fresh even roots and the priced choice) can be switched on after the opening.

  python recipe_gate_install.py WORKER_DIR [--check]

Applied after leaf_hide_install.py (fast84). Edits brain.cpp only; changes nothing unless FOW_RECIPE_AFTER is set.

Why. rc12 is rc11 with the leading team's root recipe (FOW_POSTERIOR_ROOTS=warm, FOW_WEIGHT_TOP=0,
FOW_ROOTS_EVEN=0.5, FOW_GADGET_KL=0.15). Against five earlier builds (1,600 games, 2026-12-09) it scores 60.4%
as White against rc11's 56.1% and 45.2% as Black against 54.8%. A search-side change should not care about
colour; what differs by colour is the opening it leads to. As Black rc12 answers with 1...d5 2...c5 3...e6 in 16%
of games (scoring 33%) and 1...c6 in 12%, and is a point or more down by ply 8 in 24% of games against 14%. The
hide term showed the same thing the same day: measured whole, a leaf-value change was mostly the opening it
happened to pick. This switch lets the recipe be measured with rc11's first moves.

What. FOW_RECIPE_AFTER=n (0, the default: the recipe settings apply from the first move as before). In searches
for our moves 1 to n the four recipe settings are replaced by rc11's: roots carried over and drawn by weight
(posterior mode off), FOW_WEIGHT_TOP = FOW_RECIPE_EARLY_TOP (96, rc11's value), no even draw, free choice for the
opponent at the root. From our move n+1 on the values given in the environment apply. The per-move metrics
already report posteriorMode, rootsEven and rootWorlds, so a game shows where the switch happened.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const double gadget_kl=setting("FOW_GADGET_KL",0.);\n',
     '        const double gadget_kl=setting("FOW_GADGET_KL",0.);\n'
     '        // fast85 (fast_eval/recipe_gate_install.py): FOW_RECIPE_AFTER=n keeps rc11\'s roots and the free choice for our\n'
     '        // moves 1 to n; the recipe settings given in the environment apply from move n+1.\n'
     '        const size_t recipe_after=size_t(setting("FOW_RECIPE_AFTER",0.)),recipe_early_top=size_t(setting("FOW_RECIPE_EARLY_TOP",96.));\n', 1),
    ('bot->search->gadget_kl=gadget_kl;', 'bot->search->gadget_kl=size_t(seq)>recipe_after?gadget_kl:0.;', 1),
    ('bot->search->weight_top=weight_top;', 'bot->search->weight_top=size_t(seq)>recipe_after?weight_top:recipe_early_top;', 1),
    ('bot->search->roots_even=roots_even;', 'bot->search->roots_even=size_t(seq)>recipe_after?roots_even:0.;', 1),
    ('bot->search->posterior_mode=posterior_mode;', 'bot->search->posterior_mode=size_t(seq)>recipe_after?posterior_mode:0;', 1),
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
    print('fast85 edits written')


if __name__ == '__main__':
    main()
