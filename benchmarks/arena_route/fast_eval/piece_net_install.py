"""Worker fast74: the price on material at stake reads the loss net of what the move itself takes.

  python piece_net_install.py WORKER_DIR [--check]

Applied after piece_aversion_install.py (fast73). Edits search.hpp and brain.cpp; changes nothing unless
FOW_PIECE_AVERSION is set.

Why. fast73's smoke (runs/smoke-pa, 2026-12-07): with FOW_PIECE_AVERSION=1 the move was replaced on 15 of 120
turns, and the first of them were 2.cxd5 and 4.dxc6, pawn takes pawn with a pawn able to take back. The piece
check's measure (fast64) is the most the reply can win at once after the move; it does not know that the move
has just won a man itself. For a check that looks for losses the search's boards understate that is harmless
(both readings carry the same exchange). As a price it charges every even exchange: a pawn for a pawn 0.165, a
queen for a queen 1.5. That is a rule against exchanging, not a price on risk.

What. With FOW_PIECE_AVERSION above 0 and FOW_PIECE_NET not 0 (1, the default), the loss after a root move on a
board is the most the reply can win at once less the worth of the man the move takes on that board (a pawn taken
in passing counts 1), never below 0: pawn takes pawn and is taken back, 0; queen takes a guarded pawn, 8; a
quiet move that leaves a rook where an unseen bishop takes it, 5 on the boards with that bishop. Both readings
(the whole belief and the search's own boards) change together. FOW_PIECE_NET=0 gives fast73's measure. With
FOW_PIECE_AVERSION unset the measure is fast64's, so FOW_PIECE_CHECK behaves as before.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    bool piece_measure=false;\n',
     '    bool piece_measure=false;\n'
     '    bool piece_net=false;   // fast74: the loss is read net of what the move itself takes (see fast_eval/piece_net_install.py)\n', 1),
    ('    static double hang_after(const State& before,Move m,bool side){\n',
     '    static double hang_after(const State& before,Move m,bool side,bool net=false){\n', 1),
    ('            return worst;\n'
     '        }catch(const std::exception&){return 0.;}\n',
     '            if(net&&worst>0.){\n'
     '                double gain=0.;const U target=bit(m.to);\n'
     '                for(int p=0;p<5;p++)if(before.pieces[p]&before.colors[!side]&target)gain=worth[p];\n'
     '                if(gain==0.&&(before.pieces[0]&before.colors[side]&bit(m.from))&&((m.from^m.to)&7))gain=1.;   // taken in passing\n'
     '                worst=std::max(0.,worst-gain);\n'
     '            }\n'
     '            return worst;\n'
     '        }catch(const std::exception&){return 0.;}\n', 1),
    ('loss[a]+=w*hang_after(s,root_actions[a],me);', 'loss[a]+=w*hang_after(s,root_actions[a],me,piece_net);', 1),
    ('root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me);',
     'root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me,piece_net);', 1),
    ('piece_measure=o.piece_measure;', 'piece_measure=o.piece_measure;piece_net=o.piece_net;', 1),
]
BRAIN = [
    ('        const double piece_aversion=setting("FOW_PIECE_AVERSION",0.),piece_less=setting("FOW_PIECE_LESS",1.);\n',
     '        const double piece_aversion=setting("FOW_PIECE_AVERSION",0.),piece_less=setting("FOW_PIECE_LESS",1.);\n'
     '        // FOW_PIECE_NET (1): with the aversion on, the loss is net of what the move itself takes; 0 gives fast73.\n'
     '        const double piece_net=setting("FOW_PIECE_NET",1.);\n', 1),
    ('bot->search->piece_measure=piece_check!=0.||piece_aversion>0.;',
     'bot->search->piece_measure=piece_check!=0.||piece_aversion>0.;bot->search->piece_net=piece_net!=0.&&piece_aversion>0.;', 1),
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
    print('fast74 edits written')


if __name__ == '__main__':
    main()
