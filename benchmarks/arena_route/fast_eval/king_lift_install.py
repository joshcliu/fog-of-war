"""Worker fast70: what-if on the opponent king's square alone, and a report of how well the belief knows it.

  python king_lift_install.py WORKER_DIR [--check]

Applied last, to a worker built as fast69 (after line_veto_install.py). Both parts need the match runner's
truth file (kept when an arm sets FOW_TRUTH_SHARE) and are for what-if tests only, never for a release.

Report (every search that has the truth file and a weighted belief): metric truthKingShare, the share of the
belief's weight on boards whose opponent king stands where it truly stands; truthKingBoards, the plain share of
boards. -1 when unknown.

FOW_TRUTH_KING=k: when the roots are drawn, every board with the opponent king on its true square counts k
times (the same per-board factor FOW_TRUTH_LIFT uses for the one true board; the belief itself is unchanged).
It measures what knowing the king's square alone would be worth: k = 1,000,000 is a search that is told the
square and nothing else. Metric truthKingLifted. Not to be combined with FOW_TRUTH_LIFT.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    std::vector<float> weight_adjust;   // per board of the belief: a factor on its weight when the roots are drawn',
     '    std::vector<float> weight_adjust;   // per board of the belief: a factor on its weight when the roots are drawn\n'
     '    double truth_king=1.,truth_king_share=-1.,truth_king_boards=-1.;bool truth_king_lifted=false;'),
    ('        weight_adjust.clear();truth_lifted=false;\n'
     '        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){',
     '        weight_adjust.clear();truth_lifted=false;truth_king_lifted=false;truth_king_share=truth_king_boards=-1.;\n'
     '        if(weighted_now&&!truth_file.empty()){\n'
     '            // What-if only: the opponent king\'s true square. Report the belief\'s share on it; with\n'
     '            // FOW_TRUTH_KING=k every board that has the king there counts k times when the roots are drawn.\n'
     '            std::ifstream in(truth_file);std::string fen;\n'
     '            if(std::getline(in,fen)&&!fen.empty()){\n'
     '                const State wanted=from_fen(fen);\n'
     '                const U king=wanted.pieces[5]&wanted.colors[!me];\n'
     '                if(wanted.turn==me&&king){\n'
     '                    double hit=0.,total=0.;size_t boards=0;\n'
     '                    for(size_t i=0;i<belief.states.size();i++){\n'
     '                        const State& s=belief.states[i];const double w=belief.weights[i];total+=w;\n'
     '                        if((s.pieces[5]&s.colors[!me])==king){hit+=w;boards++;}\n'
     '                    }\n'
     '                    truth_king_share=total>0.?hit/total:-1.;truth_king_boards=double(boards)/double(belief.states.size());\n'
     '                    if(truth_king!=1.&&boards){\n'
     '                        weight_adjust.assign(belief.states.size(),1.f);\n'
     '                        for(size_t i=0;i<belief.states.size();i++){\n'
     '                            const State& s=belief.states[i];\n'
     '                            if((s.pieces[5]&s.colors[!me])==king)weight_adjust[i]=float(truth_king);\n'
     '                        }\n'
     '                        truth_king_lifted=true;\n'
     '                    }\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){'),
    ('truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;',
     'truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;truth_king=o.truth_king;if(truth_king!=1.)truth_file=o.truth_file;'),
    ('        m.flag("truthLifted",truth_lifted);',
     '        m.set("truthKingShare",truth_king_share);m.set("truthKingBoards",truth_king_boards);m.flag("truthKingLifted",truth_king_lifted);\n'
     '        m.flag("truthLifted",truth_lifted);'),
]
BRAIN = [
    ('        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);',
     '        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);\n'
     '        const double truth_king=setting("FOW_TRUTH_KING",1.);'),
    ('bot->search->truth_lift=truth_lift;', 'bot->search->truth_lift=truth_lift;bot->search->truth_king=truth_king;'),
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
    print('king lift installed')


if __name__ == '__main__':
    main()
