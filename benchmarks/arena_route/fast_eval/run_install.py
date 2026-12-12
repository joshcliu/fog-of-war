"""Worker fast90: runners, a credit for our advanced pawns the opponent does not see and a price on theirs.

  python run_install.py WORKER_DIR [--check]

Applied after king_step_install.py (worker fast89). Edits search.hpp and brain.cpp; changes nothing unless
FOW_LEAF_RUN or FOW_LEAF_RUN_THEIRS is set.

Why (2026-12-10; analysis/promotion_record.py, pawn_race_value.py, lead_origin.py and the arena record by rank
band). The live build's last 200 arena games: 45 losses, 29 of them past 100 plies, 20 draws by repetition; of
35 saved long losses 24 were still level in material at ply 100, and the opponent promoted in 14 of them
against 2 for us. In games that reach ply 80 the side that promotes first scores 82 to 100% (Fogitos v11: 86%
of the 21% it promotes first in, 11% of the 18% the opponent does, 42% of the rest), and 77 to 88% of those
pawns were out of the other side's sight on the move before. In our own studies the side with more advanced
passed pawns at exactly level material scores 55 to 63% (136 to 187 games a stage). The search values a leaf
with the whole board in sight for both sides and its opponent replies knowing where our men are, so a pawn the
real opponent cannot see is worth to it only what a watched pawn is; and with nothing in view to attack the
bot shuffles (draws by repetition) where a pawn move would be progress that cannot repeat.

What. run_units(board, side): over the side's pawns three or more steps from their starting rank (fifth rank
or beyond for White): 0.2, 0.5, 1 for three, four, five steps; times 0.4 if an enemy pawn stands ahead on its
file or a neighbouring one (not passed); times 0.3 if the square ahead is occupied; times 0.25 if the other
side sees the pawn. The sum is scaled by the stage: 1 when the other side's pieces (N3 B3 R5 Q9) add up to 8
or fewer, 0 at 20 or more, linear between, so it is silent in the opening and most of the middlegame.
FOW_LEAF_RUN=r: every leaf value v becomes v + r * (1 - v) * units(our pawns).
FOW_LEAF_RUN_THEIRS=t: v - t * (1 + v) * units(their pawns, read from their side of the same board; a pawn of
theirs that we do not see counts in full).
Metrics runUnits, runUnitsTheirs: the units on the first board of the belief when we move.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

FUNCTION = '''    // fast90 (fast_eval/run_install.py). This side's pawns well on their way, weighted by how far, whether they are
    // passed, blocked, and seen by the other side; scaled down while the other side still has many pieces.
    static double run_units(const State& s,bool side) {
        const U own=s.colors[side],enemy=s.colors[!side],occupied=own|enemy;
        const int points=3*__builtin_popcountll((s.pieces[1]|s.pieces[2])&enemy)+5*__builtin_popcountll(s.pieces[3]&enemy)+9*__builtin_popcountll(s.pieces[4]&enemy);
        const double phase=points<=8?1.:points>=20?0.:(20-points)/12.;
        if(phase==0.)return 0.;
        U mine=s.pieces[0]&own;
        bool any=false;
        for(U p=mine;p;){const int from=pop(p),r=from/8;if((side?r-1:6-r)>=3){any=true;break;}}
        if(!any)return 0.;
        const U their_pawns=s.pieces[0]&enemy,seen=::visible(s,!side);
        double units=0.;
        while(mine){
            const int from=pop(mine),f=from%8,r=from/8,steps=side?r-1:6-r;
            if(steps<3)continue;
            double w=steps==3?.2:steps==4?.5:1.;
            bool passed=true;
            for(U q=their_pawns;q;){const int t=pop(q),df=t%8-f;if(df>=-1&&df<=1&&(side?t/8>r:t/8<r)){passed=false;break;}}
            if(!passed)w*=.4;
            const int ahead=from+(side?8:-8);
            if(ahead>=0&&ahead<64&&(occupied&bit(ahead)))w*=.3;
            if(seen&bit(from))w*=.25;
            units+=w;
        }
        return phase*units;
    }
'''

SEARCH = [
    ('    double leaf_shelter=0.,leaf_shelter_theirs=0.;   // fast87: price per open line at our king, credit per open line at theirs\n',
     '    double leaf_shelter=0.,leaf_shelter_theirs=0.;   // fast87: price per open line at our king, credit per open line at theirs\n'
     '    double leaf_run=0.,leaf_run_theirs=0.;   // fast90: credit for our advanced pawns out of the opponent\'s sight, price on theirs\n', 1),
    ('leaf_shelter=o.leaf_shelter;leaf_shelter_theirs=o.leaf_shelter_theirs;',
     'leaf_shelter=o.leaf_shelter;leaf_shelter_theirs=o.leaf_shelter_theirs;leaf_run=o.leaf_run;leaf_run_theirs=o.leaf_run_theirs;', 1),
    ('    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}\n',
     FUNCTION + '    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}\n', 1),
    ('                if(leaf_shelter_theirs>0.)leaf=std::min(.999,leaf+leaf_shelter_theirs*(1.-leaf)*shelter_units(boards[i],!me));\n',
     '                if(leaf_shelter_theirs>0.)leaf=std::min(.999,leaf+leaf_shelter_theirs*(1.-leaf)*shelter_units(boards[i],!me));\n'
     '                if(leaf_run>0.)leaf=std::min(.999,leaf+leaf_run*(1.-leaf)*run_units(boards[i],me));\n'
     '                if(leaf_run_theirs>0.)leaf=std::max(-.999,leaf-leaf_run_theirs*(1.+leaf)*run_units(boards[i],!me));\n', 1),
    ('                if(leaf_shelter_theirs>0.)worth=std::min(.999,worth+leaf_shelter_theirs*(1.-worth)*shelter_units(item.boards[i],!me));\n',
     '                if(leaf_shelter_theirs>0.)worth=std::min(.999,worth+leaf_shelter_theirs*(1.-worth)*shelter_units(item.boards[i],!me));\n'
     '                if(leaf_run>0.)worth=std::min(.999,worth+leaf_run*(1.-worth)*run_units(item.boards[i],me));\n'
     '                if(leaf_run_theirs>0.)worth=std::max(-.999,worth-leaf_run_theirs*(1.+worth)*run_units(item.boards[i],!me));\n', 1),
]

BRAIN = [
    ('        const size_t shelter_after=size_t(setting("FOW_LEAF_SHELTER_AFTER",0.));\n',
     '        const size_t shelter_after=size_t(setting("FOW_LEAF_SHELTER_AFTER",0.));\n'
     '        // fast90 (fast_eval/run_install.py): credit for our advanced pawns the opponent does not see, price on theirs.\n'
     '        const double leaf_run=setting("FOW_LEAF_RUN",0.),leaf_run_theirs=setting("FOW_LEAF_RUN_THEIRS",0.);\n', 1),
    ('bot->search->leaf_shelter=size_t(seq)>shelter_after?leaf_shelter:0.;',
     'bot->search->leaf_run=leaf_run;bot->search->leaf_run_theirs=leaf_run_theirs;'
     'bot->search->leaf_shelter=size_t(seq)>shelter_after?leaf_shelter:0.;', 1),
    ('                        if(!bot->belief.states.empty())m.set("shelterUnits",bot->search->shelter_units(bot->belief.states[0],bot->search->me));\n',
     '                        if(!bot->belief.states.empty())m.set("shelterUnits",bot->search->shelter_units(bot->belief.states[0],bot->search->me));\n'
     '                        if(!bot->belief.states.empty()){m.set("runUnits",bot->search->run_units(bot->belief.states[0],bot->search->me));'
     'm.set("runUnitsTheirs",bot->search->run_units(bot->belief.states[0],!bot->search->me));}\n', 1),
]


def apply(path, edits):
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
    search, bad1 = apply(native / 'search.hpp', SEARCH)
    brain, bad2 = apply(native / 'brain.cpp', BRAIN)
    if bad1 + bad2:
        sys.exit(f'{bad1 + bad2} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'search.hpp').write_text(search)
    (native / 'brain.cpp').write_text(brain)
    print('fast90 runner edits written')


if __name__ == '__main__':
    main()
