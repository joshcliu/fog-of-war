"""Worker fast87: fog shelter, a belief-independent price on lines to our king that we cannot see along.

  python shelter_install.py WORKER_DIR [--check]

Applied after see_gate_install.py (worker fast85; the lift-window what-if of fast86 is not part of this line).
Edits search.hpp and brain.cpp; changes nothing unless FOW_LEAF_SHELTER or FOW_LEAF_SHELTER_THEIRS is set.

Why (arena replays, 756 saved games among the top twenty, 2026-12-10; analysis/arena_blind_exposure.py,
arena_shelter_value.py, arena_shelter_kinds.py). 678 of the 756 games end with a side leaving its king
capturable, 528 of them to men it does not see (queen 269, rook 183, knight 44, bishop 40). A man can attack a
king unseen only along a line on which the king's side has a hidden square before its own men or a man in
view. Read two own moves BEFORE the end, so that no attack stands yet: no such line, 0.47% of moves are followed
by a blind king loss within two own moves; one line that a hidden enemy queen, rook or bishop could use, 1.72%;
two, 4.09%; three or more, 10.0%; lines whose only users are in view, 0.8 to 2.2%. The first hidden square at
distance two from the king (only the king itself looks down the line): 4.47%; at three or more: about 1%.
Greek Gift v36/v37 and Foggy Fischer v19 keep 0.37 to 0.40 such lines after their moves (73 to 77% of moves
with none), Foggy Fischer v18 kept 0.64 and Fogitos v11/v12 0.48/0.54; Foggy Fischer rose from 50% to 74%
among the top twenty between those two versions. Every price on the king tried so far read the belief, whose
chances of losing the king are 2.4 times too low against the top ten; the search itself is two plies deep and
values each sampled board with the whole board in sight, so a line nobody watches costs it nothing.

What. shelter_units(board, side): over the eight directions from the side's king, walk outward; one of its own
men shuts the line; a man it sees shuts it; a square it can neither see nor rule out (a square one of its pawns
attacks shows any man on it, so it is ruled out) opens it. An open line counts 1 if the hidden square is at
distance two, 0.3 further out, times 1 if the opponent has a queen or rook (straight) or queen or bishop
(diagonal) that the side does not see, 0.4 if it has such men but all are in sight, 0 if it has none. Plus 0.15
for every hidden knight square when an enemy knight is out of sight.
FOW_LEAF_SHELTER=s: every leaf value v becomes v - s * (1 + v) * units(our king): the chance-weighted loss of the
game from where the value stands, so it weighs double when we are winning and nothing when we are lost.
FOW_LEAF_SHELTER_THEIRS=t: v + t * (1 - v) * units(their king, read from their side of the same board).
FOW_LEAF_SHELTER_AFTER=n: both only from our move n+1 on.
Metric shelterUnits: the units at our king on the first board of the belief when we move.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

FUNCTION = '''    // fast87 (fast_eval/shelter_install.py). Lines to this side's king on which a man it does not see could stand.
    // The square next to the king is always in its sight, so the first hidden square is at distance two or more.
    static double shelter_units(const State& s,bool side) {
        U king=s.pieces[5]&s.colors[side];if(!king)return 0.;
        const int k=__builtin_ctzll(king),f0=k%8,r0=k/8;
        const U own=s.colors[side],enemy=s.colors[!side],seen=::visible(s,side);
        // A square one of the side's pawns attacks shows any man standing on it, so unseen it is known to be empty.
        U guarded=0;for(U p=s.pieces[0]&own;p;){int from=pop(p);guarded|=pawns[side][from];}
        const U known=seen|guarded,hidden_men=enemy&~seen;
        const U line_men=s.pieces[3]|s.pieces[4],diag_men=s.pieces[2]|s.pieces[4];
        const double straight=(hidden_men&line_men)?1.:(enemy&line_men)?.4:0.;
        const double diagonal=(hidden_men&diag_men)?1.:(enemy&diag_men)?.4:0.;
        static const int dirs[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
        double units=0.;
        for(int d=0;d<8;d++){
            const double kind=d<4?straight:diagonal;if(kind==0.)continue;
            int f=f0+dirs[d][0],r=r0+dirs[d][1];
            for(int step=1;f>=0&&f<8&&r>=0&&r<8;step++,f+=dirs[d][0],r+=dirs[d][1]){
                const U b=bit(r*8+f);
                if(own&b)break;
                if(!(known&b)){units+=kind*(step<=2?1.:.3);break;}
                if(enemy&b)break;
            }
        }
        if(hidden_men&s.pieces[1])units+=.15*__builtin_popcountll(knights[k]&~known&~own);
        return units;
    }
'''

SEARCH = [
    ('    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values\n',
     '    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values\n'
     '    double leaf_shelter=0.,leaf_shelter_theirs=0.;   // fast87: price per open line at our king, credit per open line at theirs\n', 1),
    ('leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;',
     'leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;leaf_shelter=o.leaf_shelter;leaf_shelter_theirs=o.leaf_shelter_theirs;', 1),
    ('    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}\n',
     FUNCTION + '    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}\n', 1),
    ('                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(boards[i],me))leaf=std::max(-.999,leaf-leaf_blind*(1.+leaf));\n',
     '                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(boards[i],me))leaf=std::max(-.999,leaf-leaf_blind*(1.+leaf));\n'
     '                if(leaf_shelter>0.)leaf=std::max(-.999,leaf-leaf_shelter*(1.+leaf)*shelter_units(boards[i],me));\n'
     '                if(leaf_shelter_theirs>0.)leaf=std::min(.999,leaf+leaf_shelter_theirs*(1.-leaf)*shelter_units(boards[i],!me));\n', 1),
    ('                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(item.boards[i],me))worth=std::max(-.999,worth-leaf_blind*(1.+worth));\n',
     '                if(leaf_blind>0.&&node->board.turn!=me&&silent_attack_on(item.boards[i],me))worth=std::max(-.999,worth-leaf_blind*(1.+worth));\n'
     '                if(leaf_shelter>0.)worth=std::max(-.999,worth-leaf_shelter*(1.+worth)*shelter_units(item.boards[i],me));\n'
     '                if(leaf_shelter_theirs>0.)worth=std::min(.999,worth+leaf_shelter_theirs*(1.-worth)*shelter_units(item.boards[i],!me));\n', 1),
]

BRAIN = [
    ('        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));\n',
     '        const size_t see_after=size_t(setting("FOW_LEAF_SEE_AFTER",0.));\n'
     '        // fast87 (fast_eval/shelter_install.py): price per open line at our king inside the search, credit per open\n'
     '        // line at theirs, both only from our move FOW_LEAF_SHELTER_AFTER+1 on.\n'
     '        const double leaf_shelter=setting("FOW_LEAF_SHELTER",0.),leaf_shelter_theirs=setting("FOW_LEAF_SHELTER_THEIRS",0.);\n'
     '        const size_t shelter_after=size_t(setting("FOW_LEAF_SHELTER_AFTER",0.));\n', 1),
    ('bot->search->hide_pawns=hide_pawns;',
     'bot->search->leaf_shelter=size_t(seq)>shelter_after?leaf_shelter:0.;bot->search->leaf_shelter_theirs=size_t(seq)>shelter_after?leaf_shelter_theirs:0.;'
     'bot->search->hide_pawns=hide_pawns;', 1),
    ('                        choice=uci(result.first);m=std::move(result.second);\n',
     '                        choice=uci(result.first);m=std::move(result.second);\n'
     '                        if(!bot->belief.states.empty())m.set("shelterUnits",bot->search->shelter_units(bot->belief.states[0],bot->search->me));\n', 1),
]


def apply(path, edits, check):
    text = path.read_text()
    bad = 0
    for old, new, count in edits:
        if text.count(old) != count:
            bad += 1
            print(f'{path.name}: {text.count(old)} matches (wanted {count}) for {old[:90]!r}')
        text = text.replace(old, new)
    return text, bad


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    search, bad1 = apply(native / 'search.hpp', SEARCH, check)
    brain, bad2 = apply(native / 'brain.cpp', BRAIN, check)
    if bad1 + bad2:
        sys.exit(f'{bad1 + bad2} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'search.hpp').write_text(search)
    (native / 'brain.cpp').write_text(brain)
    print('fast87 shelter edits written')


if __name__ == '__main__':
    main()
