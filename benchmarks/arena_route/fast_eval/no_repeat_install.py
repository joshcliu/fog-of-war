"""Worker fast72: do not set our own men up the same way a third time when an equal, equally safe move exists.

  python no_repeat_install.py WORKER_DIR [--check]

Applied last, to a worker built as fast69 (after line_veto_install.py). No what-if code: this can ship.

Why. A game is drawn when the true position stands a third time. The search looks about two plies ahead and
does not see the game's past, so at the root a move that completes a repetition is valued like any other, and
in a level position with nothing found the bot shuffles: 17% of our arena games and 20 to 31% of our local
games end by threefold repetition (the other top teams: 3 to 8%), nearly all from level material.

What. The worker keeps the placement of our own men at the start of each of our turns (read from the view,
so it needs no belief). A true position can only stand a third time if our own men stand a third time as they
did. After every other stage has chosen the move: if the chosen move would set our men as they stood at the
start of FOW_NO_REPEAT or more of our earlier turns (2: it would be the third time; 1: the second), and the
search's value of it is not below FOW_NO_REPEAT_FLOOR (default -0.15 on the -1 to 1 scale: when we are clearly
worse the draw stands), the worker plays instead the best move that does not, provided that move's value
re-read with its exact chance of losing the king at once (the king check's scan over the whole belief) is
within FOW_NO_REPEAT_SLACK (default 0.05) of the chosen move's and that chance is no higher than the chosen
move's by more than 0.005. With no such move, or no time for the scan, the chosen move stands.

FOW_NO_REPEAT=0 (default): off; the worker then plays as fast69 does.

Metrics: repeatSeen (how often the chosen move's placement has stood before), repeatOpen (moves that qualified),
repeatAvoided, repeatMove (the move that was replaced), repeatCost (re-read value given up), repeatFailed.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);',
     '        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n'
     '        const double no_repeat=setting("FOW_NO_REPEAT",0.),no_repeat_slack=setting("FOW_NO_REPEAT_SLACK",.05),'
     'no_repeat_floor=setting("FOW_NO_REPEAT_FLOOR",-.15);'),
    ('        std::vector<std::string> event_log;',
     '        std::vector<std::string> event_log;\n'
     '        std::vector<std::string> own_trail;   // our own men\'s placement at the start of each of our turns'),
    ('            Metrics m;std::string choice="-";',
     '            std::string own_now;\n'
     '            if(!views.empty()){\n'
     '                own_now=views.back();\n'
     '                for(char& c:own_now)if(!(side?(c>=\'A\'&&c<=\'Z\'):(c>=\'a\'&&c<=\'z\')))c=\'-\';\n'
     '                own_trail.push_back(own_now);\n'
     '            }\n'
     '            Metrics m;std::string choice="-";'),
    ('                if(prefix){\n'
     '                    if(empty || choice=="-")throw std::runtime_error("prefix failed");',
     '                if(no_repeat>0. && !empty && !prefix && choice!="-" && !own_now.empty() && bot->search->root_actions.size()>1\n'
     '                   && bot->search->root_values.size()==bot->search->root_actions.size()){\n'
     '                    // No repeat. A game is drawn when the true position stands a third time, and that needs our own men\n'
     '                    // to stand a third time as they did. The search does not see the game\'s past, so here: when the\n'
     '                    // chosen move would set our men as they stood at the start of no_repeat or more of our earlier turns\n'
     '                    // and we are not clearly worse, play instead the best move that does not, if its value re-read with\n'
     '                    // its exact chance of losing the king is within the slack and that chance is no higher.\n'
     '                    try{\n'
     '                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;\n'
     '                        auto placed=[&](const Move& mv){\n'
     '                            std::string s=own_now;const char man=s[mv.from];s[mv.from]=\'-\';\n'
     '                            char put=man;\n'
     '                            if(mv.promotion>=0){put=symbols[mv.promotion];if(put>=\'a\'&&put<=\'z\'&&side)put=char(put-\'a\'+\'A\');'
     'if(put>=\'A\'&&put<=\'Z\'&&!side)put=char(put-\'A\'+\'a\');}\n'
     '                            s[mv.to]=put;\n'
     '                            if((man==\'K\'||man==\'k\')&&std::abs(mv.to%8-mv.from%8)==2){\n'
     '                                const int rank=mv.from/8*8;const bool short_side=mv.to%8>mv.from%8;\n'
     '                                const int rook_from=rank+(short_side?7:0),rook_to=rank+(short_side?5:3);\n'
     '                                s[rook_to]=s[rook_from];s[rook_from]=\'-\';\n'
     '                            }\n'
     '                            return s;\n'
     '                        };\n'
     '                        auto times=[&](const std::string& s){size_t n=0;for(const auto& t:own_trail)n+=t==s;return n;};\n'
     '                        size_t chosen=actions.size();\n'
     '                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;\n'
     '                        if(chosen<actions.size()){\n'
     '                            const size_t seen=times(placed(actions[chosen]));\n'
     '                            m.set("repeatSeen",double(seen));\n'
     '                            if(double(seen)>=no_repeat&&value[chosen]>=no_repeat_floor\n'
     '                               &&bot->belief.weights.size()==bot->belief.states.size()&&now()<deadline-.08){\n'
     '                                size_t scanned=0;\n'
     '                                const Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.15)),scanned);\n'
     '                                if(scanned&&whole.size()==actions.size()){\n'
     '                                    auto reread=[&](size_t a){return -whole[a]+(1.-whole[a])*value[a];};\n'
     '                                    size_t pick=chosen,open=0;double best=-2.;\n'
     '                                    for(size_t a=0;a<actions.size();a++){\n'
     '                                        if(a==chosen||double(times(placed(actions[a])))>=no_repeat)continue;\n'
     '                                        if(whole[a]>whole[chosen]+.005||reread(a)<reread(chosen)-no_repeat_slack)continue;\n'
     '                                        open++;if(reread(a)>best){best=reread(a);pick=a;}\n'
     '                                    }\n'
     '                                    m.set("repeatOpen",double(open));\n'
     '                                    if(pick!=chosen){\n'
     '                                        m.flag("repeatAvoided",true);m.text("repeatMove",choice);m.set("repeatCost",reread(chosen)-best);\n'
     '                                        choice=uci(actions[pick]);\n'
     '                                    }\n'
     '                                }\n'
     '                            }\n'
     '                        }\n'
     '                    }catch(const std::exception&){m.flag("repeatFailed",true);}   // the chosen move stands\n'
     '                }\n'
     '                if(prefix){\n'
     '                    if(empty || choice=="-")throw std::runtime_error("prefix failed");'),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad = 0
    text = (native / 'brain.cpp').read_text()
    for old, new in BRAIN:
        if text.count(old) != 1:
            bad += 1
            print(f'brain.cpp: {text.count(old)} matches for {old[:80]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('every edit applies')
        return
    (native / 'brain.cpp').write_text(text)
    print('no repeat installed')


if __name__ == '__main__':
    main()
