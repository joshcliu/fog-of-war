"""Worker fast60: a factor on each board's weight when the search draws its roots from the belief.

  python adjust_install.py WORKER_DIR [--check]

Applied to a worker built by prepare.py after castling_install.py and posterior_install.py (the roots are drawn
in the code the fresh-roots patch rewrote). The belief itself is not changed; only weight_select() reads the
factor, so it acts on which boards become roots and on the weight each root stands for.

FOW_TRUTH_LIFT=k (what-if only, never for a release; needs the match runner's truth file, which it keeps when an
arm sets FOW_TRUTH_SHARE): the true board's weight counts k times when the roots are drawn, on every search in
which the belief still holds it. It measures what a sharper belief would be worth to the search: k = e^x stands
for a model that gives the true board x nats more than v11's does. Metric truthLifted.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    std::unordered_map<State,std::pair<double,size_t>,Hash> weight_selected;   // board -> (weight it stands for, index in the belief)',
     '    std::unordered_map<State,std::pair<double,size_t>,Hash> weight_selected;   // board -> (weight it stands for, index in the belief)\n'
     '    std::vector<float> weight_adjust;   // per board of the belief: a factor on its weight when the roots are drawn\n'
     '    double truth_lift=1.;bool truth_lifted=false;'),
    ('        auto board_weight=[&](size_t i){return belief.weights.size()==n?double(belief.weights[i]):1./scale;};',
     '        auto board_weight=[&](size_t i){return (belief.weights.size()==n?double(belief.weights[i]):1./scale)*(weight_adjust.size()==n?double(weight_adjust[i]):1.);};'),
    ('        weight_pool=&belief;weighted_now=belief.weights.size()==belief.states.size()&&belief.states.size()>1;\n'
     '        phase="harvest";',
     '        weight_pool=&belief;weighted_now=belief.weights.size()==belief.states.size()&&belief.states.size()>1;\n'
     '        weight_adjust.clear();truth_lifted=false;\n'
     '        if(truth_lift!=1.&&weighted_now&&!truth_file.empty()){\n'
     '            // What-if only: the true board counts truth_lift times when the roots are drawn.\n'
     '            std::ifstream in(truth_file);std::string fen;\n'
     '            if(std::getline(in,fen)&&!fen.empty()){\n'
     '                const State wanted=from_fen(fen);\n'
     '                if(wanted.turn==me)for(size_t i=0;i<belief.states.size();i++){\n'
     '                    const State& s=belief.states[i];\n'
     '                    if(s.pieces==wanted.pieces&&s.colors==wanted.colors&&s.turn==wanted.turn){\n'
     '                        weight_adjust.assign(belief.states.size(),1.f);weight_adjust[i]=float(truth_lift);truth_lifted=true;break;\n'
     '                    }\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        phase="harvest";'),
    ('        posterior_mode=o.posterior_mode;posterior_seed=o.posterior_seed;\n',
     '        posterior_mode=o.posterior_mode;posterior_seed=o.posterior_seed;truth_lift=o.truth_lift;if(truth_lift!=1.)truth_file=o.truth_file;\n'),
    ('        m.flag("weightedBelief",weighted_now);m.set("truthBeliefLift",truth_weight);',
     '        m.flag("truthLifted",truth_lifted);m.flag("weightedBelief",weighted_now);m.set("truthBeliefLift",truth_weight);'),
]
BRAIN = [
    ('        const double truth_boost=setting("FOW_TRUTH_BOOST",1.);',
     '        const double truth_boost=setting("FOW_TRUTH_BOOST",1.);\n'
     '        const double truth_lift=setting("FOW_TRUTH_LIFT",1.);'),
    ('bot->search->truth_boost=truth_boost;', 'bot->search->truth_boost=truth_boost;bot->search->truth_lift=truth_lift;'),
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
    print('fast60 edits written')


if __name__ == '__main__':
    main()
