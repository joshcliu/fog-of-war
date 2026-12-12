"""Worker fast75: the price on material at stake can leave out small losses.

  python piece_floor_install.py WORKER_DIR [--check]

Applied after piece_net_install.py (fast74). Edits search.hpp and brain.cpp; changes nothing unless
FOW_PIECE_AVERSION and FOW_PIECE_FLOOR are both set.

Why. fast74's smoke (runs/smoke-pa2, 2026-12-07): with FOW_PIECE_AVERSION=1 the first move replaced was 2.Nf3
after 1.c4 d5, for 2.Qa4: the c-pawn can be taken, one pawn at stake on every board, and the two moves read
alike. A pawn that can be taken is the ordinary state of a game (a gambit, a pawn that is won back, tension in
the centre) and the search already sees it on every board; pricing it again moves the queen out to guard pawns.
What the arena replays show us losing is pieces to men we did not see: a chance, on part of the belief, of
losing a queen, a rook or a minor piece.

What. FOW_PIECE_FLOOR=f (0 = off, the default). With the aversion on, a board's net loss after a root move that
is below f pawns counts as none. With f = 2: a pawn that can be taken, 0; a minor piece attacked by a pawn, 2; a
rook attacked by a minor piece, 2; an unguarded piece or a queen attacked by anything cheaper, its full net
loss. The mean over the belief is then the chance-weighted loss of pieces, and FOW_PIECE_LESS (the least loss a
replacement must save) can be set below one pawn, for example 0.5: a 6% chance of losing the queen.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    bool piece_net=false;   // fast74: the loss is read net of what the move itself takes (see fast_eval/piece_net_install.py)\n',
     '    bool piece_net=false;   // fast74: the loss is read net of what the move itself takes (see fast_eval/piece_net_install.py)\n'
     '    double piece_floor=0.;  // fast75: a board\'s net loss below this many pawns counts as none (fast_eval/piece_floor_install.py)\n', 1),
    ('    static double hang_after(const State& before,Move m,bool side,bool net=false){\n',
     '    static double hang_after(const State& before,Move m,bool side,bool net=false,double least=0.){\n', 1),
    ('                worst=std::max(0.,worst-gain);\n'
     '            }\n'
     '            return worst;\n',
     '                worst=std::max(0.,worst-gain);\n'
     '            }\n'
     '            if(worst<least)worst=0.;\n'
     '            return worst;\n', 1),
    ('loss[a]+=w*hang_after(s,root_actions[a],me,piece_net);', 'loss[a]+=w*hang_after(s,root_actions[a],me,piece_net,piece_floor);', 1),
    ('root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me,piece_net);',
     'root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me,piece_net,piece_floor);', 1),
    ('piece_net=o.piece_net;', 'piece_net=o.piece_net;piece_floor=o.piece_floor;', 1),
]
BRAIN = [
    ('        const double piece_net=setting("FOW_PIECE_NET",1.);\n',
     '        const double piece_net=setting("FOW_PIECE_NET",1.);\n'
     '        // FOW_PIECE_FLOOR (0 = off): with the aversion on, a board\'s net loss below this many pawns counts as none.\n'
     '        const double piece_floor=setting("FOW_PIECE_FLOOR",0.);\n', 1),
    ('bot->search->piece_net=piece_net!=0.&&piece_aversion>0.;',
     'bot->search->piece_net=piece_net!=0.&&piece_aversion>0.;bot->search->piece_floor=piece_aversion>0.?piece_floor:0.;', 1),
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
    print('fast75 edits written')


if __name__ == '__main__':
    main()
