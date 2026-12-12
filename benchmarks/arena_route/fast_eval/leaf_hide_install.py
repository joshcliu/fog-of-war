"""Worker fast84: three switches on the hide term (FOW_LEAF_HIDE), so that its form can be tested apart from its dose.

  python leaf_hide_install.py WORKER_DIR [--check]

Applied after mirror_install.py (fast83). Edits search.hpp and brain.cpp; changes nothing unless one of the three
settings below is given.

Why. FOW_LEAF_HIDE=h lowers a leaf's value by h for each of our men standing on a square the opponent sees (in
fog-of-war chess: each man it could capture). At h = 0.06 on rc11's settings it scored +8.8 [+1.7, +15.8] over 150
pairs against release/v12-def and +0.5 [-6.0, +6.8] over 200 fresh pairs (2026-12-09). The games show why the two
disagree with what the term does later in the game:

  - it replaces the first moves outright: 1.c4 in 350 of 350 games as White (rc11's settings: 1.d4 in 71%) and
    1...c5 in 99% as Black (rc11's: 1...d5 in 99%). The pawn count drives that choice;
  - as Black after 1...c5 it loses 8% of its games in under 60 plies (25 of 315; rc11's settings 9 of 700 over
    both colours), with the search's own value at -0.56 (median) on the moves before the first man is lost, and near -0.2 from
    move two in the two games traced;
  - past the opening it does what was wanted: three points fewer of our men in view through plies 20 to 79, ahead
    by three or more at ply 80 in 18 to 24% of games against 11 to 16%, and 52.4% against 49.4% in the fresh run's
    games that reach ply 60.

So the term is measured together with an opening it happens to pick. These switches take that apart.

What.
  FOW_LEAF_HIDE_AFTER=n   the term is applied only in searches for our move n+1 and later (0, the default: always).
                          With n = 10 the first ten moves are rc11's.
  FOW_LEAF_HIDE_PAWNS=0   pawns are left out of the count; only pieces and the king are charged (1, the default:
                          every man). Knowing where the opponent's pieces stand is worth four times what knowing
                          its pawns is in our what-if runs, and the pawn count is what moves the first move.
  FOW_LEAF_HIDE_ROOM=1    the charge is scaled by 1 - value^2, so that it is a fixed shift before the engine's
                          value is squashed: in a position already won or lost a man in view then costs next to
                          nothing instead of several pawns (0, the default: a flat charge).
Both expansion paths (the direct one and the batched one) apply them.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values',
     '    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values\n'
     '    bool hide_pawns=true,hide_room=false;   // fast84: form of the hide term (see fast_eval/leaf_hide_install.py)', 1),
    ('leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;',
     'leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;hide_pawns=o.hide_pawns;hide_room=o.hide_room;', 1),
    ('-leaf_hide*__builtin_popcountll(theirs&boards[i].colors[me]);',
     '-leaf_hide*(hide_room?1.-leaf*leaf:1.)*__builtin_popcountll(theirs&boards[i].colors[me]&(hide_pawns?~U(0):~boards[i].pieces[0]));', 1),
    ('-leaf_hide*__builtin_popcountll(theirs&item.boards[i].colors[me]);',
     '-leaf_hide*(hide_room?1.-worth*worth:1.)*__builtin_popcountll(theirs&item.boards[i].colors[me]&(hide_pawns?~U(0):~item.boards[i].pieces[0]));', 1),
]
BRAIN = [
    ('        const double leaf_see=setting("FOW_LEAF_SEE",0.),leaf_hide=setting("FOW_LEAF_HIDE",0.);\n',
     '        const double leaf_see=setting("FOW_LEAF_SEE",0.),leaf_hide=setting("FOW_LEAF_HIDE",0.);\n'
     '        // fast84 (fast_eval/leaf_hide_install.py): FOW_LEAF_HIDE_AFTER=n applies the hide term only from our move n+1 on;\n'
     '        // FOW_LEAF_HIDE_PAWNS=0 leaves pawns out of its count; FOW_LEAF_HIDE_ROOM=1 scales the charge by 1 - value^2.\n'
     '        const size_t hide_after=size_t(setting("FOW_LEAF_HIDE_AFTER",0.));\n'
     '        const bool hide_pawns=setting("FOW_LEAF_HIDE_PAWNS",1.)!=0.,hide_room=setting("FOW_LEAF_HIDE_ROOM",0.)!=0.;\n', 1),
    ('bot->search->leaf_see=leaf_see;bot->search->leaf_hide=leaf_hide;',
     'bot->search->leaf_see=leaf_see;bot->search->leaf_hide=size_t(seq)>hide_after?leaf_hide:0.;'
     'bot->search->hide_pawns=hide_pawns;bot->search->hide_room=hide_room;', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    out = {}
    bad = 0
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        out[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in out.items():
        (native / name).write_text(text)
    print('fast84 edits written')


if __name__ == '__main__':
    main()
