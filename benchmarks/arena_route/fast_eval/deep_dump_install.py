"""Worker fast79: the deep check can write down its whole table.

  python deep_dump_install.py WORKER_DIR [--check]

Applied after deep_gate_install.py (fast78). Edits brain.cpp only; changes nothing unless FOW_DEEP_DUMP is set, and
with it set changes no decision: three more texts and two numbers in the turn's metrics.

Why. A replay of one arm on the small-belief bench takes about an hour and a half on twelve lanes and answers one
rule. The first rows of arm DC8 (2026-12-07) say the question is the rule: with the deep value's mean over the
belief deciding, large gaps repair blunders (Bb4-e1 0.78 to 0.09, Qf6-e5 1.11 to 0.11) and small or even large
ones walk into the board the belief gave two percent (h6-h4 against Greek Gift, three replays of three). Whether a
flatter weighting, a veto on boards where the replacement is much worse, or a larger threshold separates the two
needs each candidate's value on each board, which the metrics did not hold.

What. FOW_DEEP_DUMP=1: after the deep check's searches,
  deepMoves   the candidates in order (the chosen move, the search's next best, then the scan's), UCI, spaces
  deepSearch  the search's own value of each candidate
  deepTable   one entry per board finished for every candidate: weight,value,value,...; (values for us)
  deepWhole   the belief's whole weight; deepMass the weight of the boards in the table
so that any rule over the table can be read offline against the true board (decision_bench/deep_rules.py).

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const size_t deep_max=size_t(setting("FOW_DEEP_MAX",0.));const double deep_bank=setting("FOW_DEEP_BANK",0.);\n',
     '        const size_t deep_max=size_t(setting("FOW_DEEP_MAX",0.));const double deep_bank=setting("FOW_DEEP_BANK",0.);\n'
     '        const bool deep_dump=setting("FOW_DEEP_DUMP",0.)!=0.;   // fast79: write the deep check\'s table into the metrics (fast_eval/deep_dump_install.py)\n', 1),
    ('                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);\n',
     '                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);\n'
     '                        if(deep_dump){\n'
     '                            std::ostringstream names,searched,table;table.precision(4);searched.precision(4);\n'
     '                            for(size_t k=0;k<picks.size();k++){names<<(k?" ":"")<<uci(actions[picks[k]]);searched<<(k?" ":"")<<value[picks[k]];}\n'
     '                            for(size_t b=0;b<boards.size();b++){\n'
     '                                bool complete=true;\n'
     '                                for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;\n'
     '                                if(!complete)continue;\n'
     '                                table<<(weighted?double(weights[boards[b]]):1.);\n'
     '                                for(size_t k=0;k<picks.size();k++)table<<","<<cells[b][k].result;\n'
     '                                table<<";";\n'
     '                            }\n'
     '                            double whole_weight=0.;\n'
     '                            for(size_t i=0;i<states.size();i++)whole_weight+=weighted?double(weights[i]):1.;\n'
     '                            m.text("deepMoves",names.str());m.text("deepSearch",searched.str());m.text("deepTable",table.str());\n'
     '                            m.set("deepWhole",whole_weight);m.set("deepMass",mass);\n'
     '                        }\n', 1),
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
    print('fast79 edits written')


if __name__ == '__main__':
    main()
