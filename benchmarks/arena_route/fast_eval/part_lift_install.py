"""Worker fast71: what-if on parts of the true board, and a report of how well the belief knows each part.

  python part_lift_install.py WORKER_DIR [--check]

Applied last, to a worker built as fast70 (after king_lift_install.py). Both halves need the match runner's
truth file (kept when an arm sets FOW_TRUTH_SHARE) and are for what-if tests only, never for a release.

The parts, all of the opponent's men as they truly stand at our turn:

  1  queen    the squares of its queens
  2  pieces   the squares of its knights, bishops, rooks and queens
  3  pawns    the squares of its pawns
  4  threat   which of its men attack our king's square or a square next to it (man and square; none is a value)

Report (every search that has the truth file and a weighted belief): metrics truthQueenShare, truthPiecesShare,
truthPawnsShare, truthThreatShare: the share of the belief's weight on boards that agree with the truth on that
part. -1 when unknown.

FOW_TRUTH_PART=p with FOW_TRUTH_PART_LIFT=k: when the roots are drawn, every board that agrees with the truth on
part p counts k times (the same per-board factor FOW_TRUTH_KING uses; the belief itself is unchanged).
k = 1,000,000 is a search that is told that part and nothing else. Metric truthPartLifted. Not to be combined
with FOW_TRUTH_KING or FOW_TRUTH_LIFT.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    double truth_king=1.,truth_king_share=-1.,truth_king_boards=-1.;bool truth_king_lifted=false;',
     '    double truth_king=1.,truth_king_share=-1.,truth_king_boards=-1.;bool truth_king_lifted=false;\n'
     '    double truth_part=0.,truth_part_lift=1.;std::array<double,4> truth_part_share{{-1.,-1.,-1.,-1.}};bool truth_part_lifted=false;'),
    ('        weight_adjust.clear();truth_lifted=false;truth_king_lifted=false;truth_king_share=truth_king_boards=-1.;',
     '        weight_adjust.clear();truth_lifted=false;truth_king_lifted=false;truth_king_share=truth_king_boards=-1.;\n'
     '        truth_part_lifted=false;truth_part_share.fill(-1.);'),
    ('        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){\n'
     '            // What-if only: the true board counts truth_lift times when the roots are drawn.',
     '        if(weighted_now&&!truth_file.empty()){\n'
     '            // What-if only: parts of the true board (0 the opponent\'s queens; 1 its knights, bishops, rooks and\n'
     '            // queens; 2 its pawns; 3 its men that attack our king\'s square or a square next to it). Report the\n'
     '            // belief\'s share on boards that agree with the truth on each; with FOW_TRUTH_PART=p (1 to 4) and\n'
     '            // FOW_TRUTH_PART_LIFT=k every board that agrees on part p counts k times when the roots are drawn.\n'
     '            std::ifstream in(truth_file);std::string fen;\n'
     '            if(std::getline(in,fen)&&!fen.empty()){\n'
     '                const State wanted=from_fen(fen);\n'
     '                if(wanted.turn==me){\n'
     '                    const U own_king=wanted.pieces[5]&wanted.colors[me];\n'
     '                    U zone=0;if(own_king){const int q=__builtin_ctzll(own_king);zone=kings[q]|bit(q);}\n'
     '                    auto threat=[&](const State& s,std::array<U,6>& by){\n'
     '                        const U foe=s.colors[!me],occupied=s.occupied();U all=0,rest=zone;\n'
     '                        while(rest){const int q=pop(rest);\n'
     '                            all|=((pawns[me][q]&s.pieces[0])|(knights[q]&s.pieces[1])|(kings[q]&s.pieces[5])|\n'
     '                                  (slides(q,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|\n'
     '                                  (slides(q,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&foe;}\n'
     '                        for(int k=0;k<6;k++)by[k]=s.pieces[k]&all;\n'
     '                    };\n'
     '                    std::array<U,6> want_by{};threat(wanted,want_by);\n'
     '                    const U wfoe=wanted.colors[!me];\n'
     '                    double total=0.;std::array<double,4> hit{};std::array<size_t,4> boards{};\n'
     '                    std::vector<unsigned char> agree(belief.states.size(),0);\n'
     '                    for(size_t i=0;i<belief.states.size();i++){\n'
     '                        const State& s=belief.states[i];const double w=belief.weights[i];total+=w;const U foe=s.colors[!me];\n'
     '                        bool ok[4];\n'
     '                        ok[0]=(s.pieces[4]&foe)==(wanted.pieces[4]&wfoe);\n'
     '                        ok[1]=ok[0]&&(s.pieces[1]&foe)==(wanted.pieces[1]&wfoe)&&(s.pieces[2]&foe)==(wanted.pieces[2]&wfoe)\n'
     '                              &&(s.pieces[3]&foe)==(wanted.pieces[3]&wfoe);\n'
     '                        ok[2]=(s.pieces[0]&foe)==(wanted.pieces[0]&wfoe);\n'
     '                        std::array<U,6> by{};threat(s,by);ok[3]=by==want_by;\n'
     '                        for(int p=0;p<4;p++)if(ok[p]){hit[p]+=w;boards[p]++;agree[i]|=(unsigned char)(1<<p);}\n'
     '                    }\n'
     '                    for(int p=0;p<4;p++)truth_part_share[p]=total>0.?hit[p]/total:-1.;\n'
     '                    const int part=int(truth_part)-1;\n'
     '                    if(part>=0&&part<4&&truth_part_lift!=1.&&boards[part]){\n'
     '                        weight_adjust.assign(belief.states.size(),1.f);\n'
     '                        for(size_t i=0;i<belief.states.size();i++)if(agree[i]>>part&1)weight_adjust[i]=float(truth_part_lift);\n'
     '                        truth_part_lifted=true;\n'
     '                    }\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){\n'
     '            // What-if only: the true board counts truth_lift times when the roots are drawn.'),
    ('truth_king=o.truth_king;if(truth_king!=1.)truth_file=o.truth_file;',
     'truth_king=o.truth_king;if(truth_king!=1.)truth_file=o.truth_file;'
     'truth_part=o.truth_part;truth_part_lift=o.truth_part_lift;if(truth_part_lift!=1.)truth_file=o.truth_file;'),
    ('        m.flag("truthLifted",truth_lifted);',
     '        m.set("truthQueenShare",truth_part_share[0]);m.set("truthPiecesShare",truth_part_share[1]);'
     'm.set("truthPawnsShare",truth_part_share[2]);m.set("truthThreatShare",truth_part_share[3]);m.flag("truthPartLifted",truth_part_lifted);\n'
     '        m.flag("truthLifted",truth_lifted);'),
]
BRAIN = [
    ('        const double truth_king=setting("FOW_TRUTH_KING",1.);',
     '        const double truth_king=setting("FOW_TRUTH_KING",1.);\n'
     '        const double truth_part=setting("FOW_TRUTH_PART",0.),truth_part_lift=setting("FOW_TRUTH_PART_LIFT",1.);'),
    ('bot->search->truth_king=truth_king;',
     'bot->search->truth_king=truth_king;bot->search->truth_part=truth_part;bot->search->truth_part_lift=truth_part_lift;'),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad, texts = 0, {}
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new in edits:
            if text.count(old) != 1:
                bad += 1
                print(f'{name}: {text.count(old)} matches for {old[:80]!r}')
            text = text.replace(old, new)
        texts[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('every edit applies')
        return
    for name, text in texts.items():
        (native / name).write_text(text)
    print('part lift installed')


if __name__ == '__main__':
    main()
