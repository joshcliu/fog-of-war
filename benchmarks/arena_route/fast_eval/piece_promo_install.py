"""Worker fast76: the net piece loss counts a promotion as what it is.

  python piece_promo_install.py WORKER_DIR [--check]

Applied after piece_floor_install.py (fast75). Edits search.hpp only; changes nothing unless FOW_PIECE_AVERSION
is set (and FOW_PIECE_NET is not 0).

Why. fast74's smoke (runs/smoke-pa2, 2026-12-07): a promotion (b2b1r) was replaced because the new rook could
be taken on 62% of the belief, read as 3.1 pawns at stake. A pawn that promotes and is taken has lost a pawn,
not a rook: the net reading counted what a capture wins but not what a promotion wins.

What. In the net reading a promoting move's gain is raised by the new man's worth less one pawn. A queen made
and taken at once: 9 - 8 = 1 pawn (none with FOW_PIECE_FLOOR=2); a queen made that stands: nothing.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('                if(gain==0.&&(before.pieces[0]&before.colors[side]&bit(m.from))&&((m.from^m.to)&7))gain=1.;   // taken in passing\n',
     '                if(gain==0.&&(before.pieces[0]&before.colors[side]&bit(m.from))&&((m.from^m.to)&7))gain=1.;   // taken in passing\n'
     '                if(m.promotion>=1&&m.promotion<=4)gain+=worth[m.promotion]-1.;   // fast76: a promotion wins the new man less the pawn\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    text = (native / 'search.hpp').read_text()
    bad = 0
    for old, new, count in SEARCH:
        if text.count(old) != count:
            bad += 1
            print(f'search.hpp: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'search.hpp').write_text(text)
    print('fast76 edits written')


if __name__ == '__main__':
    main()
