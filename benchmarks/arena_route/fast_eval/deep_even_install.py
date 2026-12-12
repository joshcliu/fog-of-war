"""Worker fast80: the deep check's mean can spread part of the weight evenly over the boards.

  python deep_even_install.py WORKER_DIR [--check]

Applied after deep_dump_install.py (fast79). Edits brain.cpp only; changes nothing unless FOW_DEEP_EVEN is set.

Why. On the small-belief bench (2026-12-07, runs/small-bench, arm DCD read with decision_bench/deep_rules.py) the
deep check with the belief's own weights repairs blunders and walks into others: a move that is better on most
of the belief and lost on a board holding two percent of it (h6-h4 against Greek Gift), and that board was the
true one. The belief's small weights are honest on ordinary turns and are not on the turns that lose games,
because a strong opponent steers for the positions we think unlikely. With a share of the weight spread evenly
over the boards the same table gives the repairs without the walk-ins: on the first 78 rows the turning
positions cost 0.58 with the search's move, 0.43 with the belief's weights and 0.31 with a quarter or a half
spread evenly, the ordinary positions 0.06 in all three. It is Greek Gift's root recipe (half of the roots by
weight, half evenly) applied to the deep check.

What. FOW_DEEP_EVEN=x (0, the default: the belief's weights). A candidate's deep value is
(1 - x) * the mean by weight + x * the plain mean, both over the boards finished for every candidate.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const bool deep_dump=setting("FOW_DEEP_DUMP",0.)!=0.;',
     '        const double deep_even=setting("FOW_DEEP_EVEN",0.);   // fast80: share of the weight spread evenly in the deep mean (fast_eval/deep_even_install.py)\n'
     '        const bool deep_dump=setting("FOW_DEEP_DUMP",0.)!=0.;', 1),
    ('                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);\n',
     '                        if(deep_even>0.&&mass>0.&&used>0){\n'
     '                            Vec plain(picks.size(),0.);\n'
     '                            for(size_t b=0;b<boards.size();b++){\n'
     '                                bool complete=true;\n'
     '                                for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;\n'
     '                                if(!complete)continue;\n'
     '                                for(size_t k=0;k<picks.size();k++)plain[k]+=cells[b][k].result;\n'
     '                            }\n'
     '                            // deep[k] is still a sum by weight here and is divided by mass below.\n'
     '                            for(size_t k=0;k<picks.size();k++)deep[k]=(1.-deep_even)*deep[k]+deep_even*mass*plain[k]/double(used);\n'
     '                            m.set("deepEven",deep_even);\n'
     '                        }\n'
     '                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);\n', 1),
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
    print('fast80 edits written')


if __name__ == '__main__':
    main()
