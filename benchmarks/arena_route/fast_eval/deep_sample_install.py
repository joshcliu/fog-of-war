"""Worker fast81: the deep check can take part of its boards evenly from the rest of a large belief.

  python deep_sample_install.py WORKER_DIR [--check]

Applied after deep_even_install.py (fast80). Edits brain.cpp only; changes nothing unless FOW_DEEP_SAMPLE is set,
except that with FOW_DEEP_MAX above 0 the boards are always taken heaviest first (before, a belief no larger than
FOW_DEEP_BOARDS was searched in the belief's own order, so a time limit cut an arbitrary part).

Why. The deep check with a quarter of the weight spread evenly halves the cost of the turning positions with
small beliefs (2026-12-07, runs/small-bench). Those are 30% of the cost of all the turning positions; the other
70% lies in beliefs of more than 256 boards, where the heaviest boards alone are not the position (the deep
check's first test, 2026-11-29, lost 11 points on exactly that). Greek Gift's roots are half by weight and half
drawn evenly; the same recipe for the deep check's boards lets the table stand for the whole belief.

What. FOW_DEEP_SAMPLE=n (0, the default). When the belief has more boards than FOW_DEEP_BOARDS, the deep check
takes the FOW_DEEP_BOARDS - n heaviest and n drawn evenly, without replacement, from all the others; a drawn
board stands for an n-th of the others' whole weight in the mean by weight (so that mean estimates the mean
over the whole belief), and counts like any board in the even share (FOW_DEEP_EVEN). In the dumped table
(FOW_DEEP_DUMP) a drawn board's weight is written negative; deepDrawn is their number.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

BRAIN = [
    ('        const double deep_even=setting("FOW_DEEP_EVEN",0.);',
     '        const size_t deep_sample=size_t(setting("FOW_DEEP_SAMPLE",0.));   // fast81: boards drawn evenly from the rest of a large belief (fast_eval/deep_sample_install.py)\n'
     '        const double deep_even=setting("FOW_DEEP_EVEN",0.);', 1),
    ('                        if(weighted&&take<boards.size())\n'
     '                            std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});\n',
     '                        if(weighted&&(take<boards.size()||deep_max>0))\n'
     '                            std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});\n'
     '                        std::vector<double> deep_weight;size_t deep_drawn=0;\n'
     '                        if(deep_sample>0&&weighted&&take<boards.size()&&take>1){\n'
     '                            const size_t n=std::min(deep_sample,take-1),heavy=take-n;\n'
     '                            std::mt19937_64 pick(0x9E3779B97F4A7C15ULL*(uint64_t(seq)+1)^uint64_t(states.size()));\n'
     '                            for(size_t j=0;j<n;j++){\n'
     '                                const size_t at=heavy+j,from=at+size_t(pick()%(boards.size()-at));\n'
     '                                std::swap(boards[at],boards[from]);\n'
     '                            }\n'
     '                            double rest=0.;\n'
     '                            for(size_t i=heavy;i<boards.size();i++)rest+=double(weights[boards[i]]);\n'
     '                            deep_weight.resize(take);\n'
     '                            for(size_t i=0;i<take;i++)deep_weight[i]=i<heavy?double(weights[boards[i]]):rest/double(n);\n'
     '                            deep_drawn=n;\n'
     '                        }\n', 1),
    ('                            const double w=weighted?double(weights[boards[b]]):1.;\n'
     '                            for(size_t k=0;k<picks.size();k++)deep[k]+=w*cells[b][k].result;\n',
     '                            const double w=!deep_weight.empty()?deep_weight[b]:weighted?double(weights[boards[b]]):1.;\n'
     '                            for(size_t k=0;k<picks.size();k++)deep[k]+=w*cells[b][k].result;\n', 1),
    ('                                table<<(weighted?double(weights[boards[b]]):1.);\n',
     '                                table<<(!deep_weight.empty()?(b+deep_drawn>=boards.size()?-deep_weight[b]:deep_weight[b]):weighted?double(weights[boards[b]]):1.);\n', 1),
    ('                            m.set("deepWhole",whole_weight);m.set("deepMass",mass);\n',
     '                            m.set("deepWhole",whole_weight);m.set("deepMass",mass);m.set("deepDrawn",double(deep_drawn));\n', 1),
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
    print('fast81 edits written')


if __name__ == '__main__':
    main()
