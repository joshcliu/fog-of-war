"""Worker fast89: a floor under the king check from the lines left open at our king (FOW_KING_STEP).

  python king_step_install.py WORKER_DIR [--check]

Applied after shelter_install.py (worker fast87); fast89 = fast87 plus this step. Edits brain.cpp only; changes nothing unless FOW_KING_STEP is set.

Why. Of the games Fogitos ends by leaving its king capturable to men it does not see, 68 to 77% are king moves
onto the attacked square (arena v11 and v12: 0.41 and 0.44 of 0.60 and 0.58 per 100 moves; rc11 against v12-def on
Sketch5: 0.36 of 0.46). Over the 756 saved arena games a king move is followed at once by such an end in 0.27% of
cases when the square it reaches has no open line (analysis/arena_blind_exposure.py), 2.1% with one, 4.7% with
two, 5.8% with three; for other moves 0.03, 0.6, 1.3, 3.0%. The king check prices a move's chance of losing the
king from the belief's boards alone, and those chances are 2.4 times too low against the top ten.

What. FOW_KING_STEP=x. For every root move the shelter units at our king after the move (search.hpp
shelter_units, mean over the first twelve boards of the belief) give a chance x * 0.022 * units for a king move
and x * 0.006 * units for any other (capped at 0.5). The king check's chance for the move becomes
1 - (1 - belief chance)(1 - that), and the searched move is also replaced when its floor is higher than the best
re-read move's by the gap (0.02; 0.003 in the opening turns) or more and that move re-reads better by the same gap.
Metrics kingStep, kingStepBest, kingStepRule.

fast88 (kept as king_step_install_fast88.py) replaced on ANY difference in the floor; in its eight-game smoke that
swapped the searched move for the best re-read move in 14 to 18% of all moves (the searched move is the pick of the
averaged strategy, not the move with the highest value, so a better re-read move nearly always exists). Its screen
was stopped unread after five minutes (2026-12-10 05:05 UTC) and fast88 is not used with FOW_KING_STEP.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const double king_self=setting("FOW_KING_SELF",0.);\n',
     '        const double king_self=setting("FOW_KING_SELF",0.);\n'
     '        // fast89 (fast_eval/king_step_install.py): FOW_KING_STEP=x adds to the chance of losing the king the arena\'s rate\n'
     '        // per line left open at our king after the move (2.2% a line for a king move, 0.6% otherwise, times x).\n'
     '        const double king_step=setting("FOW_KING_STEP",0.);\n', 1),
    ('                    auto risk=[&](size_t a){return std::min(1.,(king_pessimist?std::max(whole[a],sample[a]):whole[a])+king_trap*trap[a]);};\n',
     '                    Vec step(whole.size(),0.);\n'
     '                    if(king_step>0.&&!bot->belief.states.empty()){\n'
     '                        const size_t step_boards=std::min<size_t>(bot->belief.states.size(),12);\n'
     '                        const int step_king=policy::KingWatch(bot->belief.states[0],bot->search->me).king;\n'
     '                        for(size_t a=0;a<actions.size();a++){\n'
     '                            double units=0.;size_t n=0;\n'
     '                            for(size_t i=0;i<step_boards;i++){\n'
     '                                try{units+=bot->search->shelter_units(::apply(bot->belief.states[i],actions[a]),bot->search->me);n++;}catch(const std::exception&){}\n'
     '                            }\n'
     '                            if(n)step[a]=std::min(.5,king_step*(actions[a].from==step_king?.022:.006)*units/double(n));\n'
     '                        }\n'
     '                    }\n'
     '                    auto risk=[&](size_t a){const double base=std::min(1.,(king_pessimist?std::max(whole[a],sample[a]):whole[a])+king_trap*trap[a]);return 1.-(1.-base)*(1.-step[a]);};\n', 1),
    ('                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+gap_now\n'
     '                            &&(plain_rule?(understated||self_rule):(risk(searched)>=gap_now&&risk(best)<risk(searched)));\n',
     '                        const bool step_rule=king_step>0.&&step[searched]-step[best]>=gap_now&&risk(best)<risk(searched);\n'
     '                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+gap_now\n'
     '                            &&(plain_rule?(understated||self_rule||step_rule):(risk(searched)>=gap_now&&risk(best)<risk(searched)));\n', 1),
    ('                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);\n',
     '                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);\n'
     '                        if(king_step>0.){m.set("kingStep",step[searched]);m.set("kingStepBest",step[best]);m.flag("kingStepRule",step_rule&&replace&&!understated);}\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    text = (native / 'brain.cpp').read_text()
    bad = 0
    for old, new, count in BRAIN:
        if text.count(old) != count:
            bad += 1
            print(f'brain.cpp: {text.count(old)} matches (wanted {count}) for {old[:90]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'brain.cpp').write_text(text)
    print('fast89 king-step edits written')


if __name__ == '__main__':
    main()
