"""Worker fast61: part of the root draw can be even instead of by weight.

  python even_install.py WORKER_DIR [--check]

Applied after castling_install.py, posterior_install.py and adjust_install.py (fast60).

The search draws its roots from the belief: the heaviest boards for certain, the rest by priority sampling in
proportion to weight, each drawn board standing for max(its weight, the threshold). FOW_ROOTS_EVEN=x (0 to 1,
default 0 = unchanged) draws the rest in proportion to (1-x) * weight + x * (the mean weight of the boards not
taken for certain): at 0.5 half of the draw is spread evenly over the boards, at 1 all of it. A drawn board then
stands for its weight divided by its chance of being drawn, so the roots still stand for the whole belief without
bias. Greek Gift draw 64 by weight and 64 evenly; with a priced choice at the root the even part is what puts
unlikely but dangerous boards in front of the search at their true (small) weight.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    double truth_lift=1.;bool truth_lifted=false;',
     '    double truth_lift=1.;bool truth_lifted=false;\n'
     '    double roots_even=0.;   // share of the sampled part of the root draw that is spread evenly over the boards'),
    ('        for(size_t j=certain;j<n;j++){\n'
     '            if((j&4095)==0)check_time(hard_deadline);\n'
     '            keys[j].first/=std::max(1e-12,std::generate_canonical<double,53>(private_draw?*private_draw:rng));\n'
     '        }',
     '        // A board is drawn in proportion to its size: its weight, or a mix of its weight and the mean weight.\n'
     '        double even_size=0.;const double by_weight=1.-std::min(1.,std::max(0.,roots_even));\n'
     '        if(by_weight<1.){\n'
     '            double tail=0.;for(size_t j=certain;j<n;j++)tail+=keys[j].first;\n'
     '            even_size=(1.-by_weight)*tail/double(n-certain);\n'
     '        }\n'
     '        auto size_of=[&](size_t i){return by_weight*board_weight(i)+even_size;};\n'
     '        for(size_t j=certain;j<n;j++){\n'
     '            if((j&4095)==0)check_time(hard_deadline);\n'
     '            keys[j].first=(by_weight*keys[j].first+even_size)/std::max(1e-12,std::generate_canonical<double,53>(private_draw?*private_draw:rng));\n'
     '        }'),
    ('            weight_selected.emplace(belief.states[i],std::make_pair(std::max(1e-12,std::max(board_weight(i),tau)*scale),i));',
     '            // It stands for its weight over its chance of being drawn, min(1, size / threshold).\n'
     '            weight_selected.emplace(belief.states[i],std::make_pair(std::max(1e-12,(by_weight<1.?board_weight(i)*std::max(1.,tau/std::max(1e-300,size_of(i))):std::max(board_weight(i),tau))*scale),i));'),
    ('truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;',
     'truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;roots_even=o.roots_even;'),
    ('        m.flag("truthLifted",truth_lifted);',
     '        m.flag("truthLifted",truth_lifted);m.set("rootsEven",roots_even);'),
]
BRAIN = [
    ('        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);',
     '        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);\n'
     '        const double roots_even=setting("FOW_ROOTS_EVEN",0.);'),
    ('bot->search->truth_lift=truth_lift;', 'bot->search->truth_lift=truth_lift;bot->search->roots_even=roots_even;'),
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
        print('all edits apply')
        return
    for name, text in texts.items():
        (native / name).write_text(text)
    print('fast61 edits written')


if __name__ == '__main__':
    main()
