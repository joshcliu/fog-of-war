"""Worker fast73: a price on material the reply can take at once, read over the whole belief.

  python piece_aversion_install.py WORKER_DIR [--check]

Applied after no_repeat_install.py (fast72). Edits brain.cpp only; uses the piece check's measure (fast64,
piece_install.py) and changes nothing unless FOW_PIECE_AVERSION is set.

Why. In the arena our lost games turn on one move made from a level or better position (an engine that sees the
board: 15 of v12-rc9's 15 saved losses), and half of those moves are a queen or a king taking or stepping where
an unseen man takes it back: Qd1xd3 on a rook guarded by a queen on a6, Qh6xh4 on a pawn guarded along the rank,
Kc1xb2 on a rook guarded down the file. The piece check of fast64 showed the search is not short of boards in
such cases: its own boards state the loss and it takes the chance (a queen moved where 41% of the belief attacks
it), because by its numbers the gain on the other boards pays. Against the arena's top teams the chance is
understated: a stated chance of 1 to 15% of losing the king at once comes true about twice as often against an
opponent that knows where our men are (analysis/king_risk_by_side.py), and a man of theirs that we can take
is guarded more often than our belief says. The king has FOW_KING_AVERSION for this; material had nothing.

What. FOW_PIECE_AVERSION=x (0 = off, the default). With x above 0 the piece measure runs on every turn (as
FOW_PIECE_CHECK=-1 does): for each root move, the pawns the reply can win at once, averaged over the whole
belief by weight (one exchange deep; see piece_install.py). Each move's re-read value is lowered by
x * FOW_PIECE_UNIT (0.165 a pawn) times that loss, so with x = 1 a loss at once counts about twice: once in the
search's own value, once here. The move standing after the king check is replaced by the move that re-reads
best when that move's loss is lower by FOW_PIECE_LESS pawns or more (1.0), it re-reads better by FOW_KING_GAP,
and its chance of losing the king at once is not higher by that gap. The log gains pieceAverse (the price
alone would have replaced the move); pieceOverride and pieceSearchedMove as before.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const double piece_check=setting("FOW_PIECE_CHECK",0.),piece_gap=setting("FOW_PIECE_GAP",.75),piece_unit=setting("FOW_PIECE_UNIT",.165);\n',
     '        const double piece_check=setting("FOW_PIECE_CHECK",0.),piece_gap=setting("FOW_PIECE_GAP",.75),piece_unit=setting("FOW_PIECE_UNIT",.165);\n'
     '        // FOW_PIECE_AVERSION: every root move pays this many times the pawns the reply can win at once over the whole belief\n'
     '        // (see fast_eval/piece_aversion_install.py). 0 off. FOW_PIECE_LESS: the least such loss a replacement must save, in pawns.\n'
     '        const double piece_aversion=setting("FOW_PIECE_AVERSION",0.),piece_less=setting("FOW_PIECE_LESS",1.);\n', 1),
    ('bot->search->piece_measure=piece_check!=0.;', 'bot->search->piece_measure=piece_check!=0.||piece_aversion>0.;', 1),
    ('                        if(piece_check!=0.&&bot->search->root_piece_sample.size()==actions.size()){\n',
     '                        if((piece_check!=0.||piece_aversion>0.)&&bot->search->root_piece_sample.size()==actions.size()){\n', 1),
    ('                                auto piece_reread=[&](size_t a){return reread(a)-piece_unit*std::max(0.,piece_whole[a]-piece_sample[a]);};\n',
     '                                auto piece_reread=[&](size_t a){return reread(a)-piece_unit*std::max(0.,piece_whole[a]-piece_sample[a])-piece_aversion*piece_unit*piece_whole[a];};\n', 1),
    ('                                const bool piece_replace=piece_check>0.&&piece_understated&&piece_best!=current\n',
     '                                const bool piece_averse=piece_aversion>0.&&piece_whole[current]-piece_whole[piece_best]>=piece_less;\n'
     '                                const bool piece_replace=((piece_check>0.&&piece_understated)||piece_averse)&&piece_best!=current\n', 1),
    ('m.flag("pieceUnderstated",piece_understated);', 'm.flag("pieceUnderstated",piece_understated);m.flag("pieceAverse",piece_averse);', 1),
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
    print('fast73 edits written')


if __name__ == '__main__':
    main()
