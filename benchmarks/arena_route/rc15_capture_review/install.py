"""Apply the capture review to a private copy of the frozen RC12c sources."""
from pathlib import Path
import shutil


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected parent source near {old[:90]}")
    return text.replace(old, new)


def install(package):
    native = package / 'native'
    shutil.copy2(Path(__file__).with_name('capture_review.hpp'), native / 'capture_review.hpp')
    search = native / 'search.hpp'
    text = replace(search.read_text(), '    Vec root_king_sample;',
        '    bool collect_review_roots=false;\n'
        '    std::vector<std::pair<State,double>> review_roots;\n    Vec root_king_sample;')
    text = replace(text, '        root_king_sample.assign(actual->actions.size(),0.);', '''
        review_roots.clear();
        if(collect_review_roots){
            review_roots.reserve(weighted.size());
            for(size_t i=0;i<weighted.size();++i)
                review_roots.emplace_back(weighted[i].first->board,weights[i]);
        }
        root_king_sample.assign(actual->actions.size(),0.);''')
    search.write_text(text)

    brain = native / 'brain.cpp'
    text = replace(brain.read_text(), '#include "decision_layer.hpp"',
                   '#include "decision_layer.hpp"\n#include "capture_review.hpp"')
    text = replace(text, '        const double search_cap=', '''
        const int review_mode=int(setting("FOW_CAPTURE_REVIEW",0.));
        const double search_cap=''')
    text = replace(text, '                if(!empty && now()<deadline){', '''
                double review_budget=0.;
                U review_seen=0;
                if(review_mode>0 && !prefix && !empty && current && bank>=20. && !views.empty()){
                    const State& anchor=bot->belief.states.front();
                    bool possible=false;
                    moves(anchor,side,[&](Move a){if(capture_review::ordinary_capture(anchor,a))possible=true;});
                    if(possible){
                        for(int sq=0;sq<64;sq++)if(views.back()[sq]!='?')review_seen|=bit(sq);
                        review_budget=.080;
                    }
                }
                bot->search->collect_review_roots=review_budget>0.;
                if(!empty && now()<deadline){''')
    text = replace(text, 'bot->history,part,rounds,!rounds,deadline);\n                        choice=uci(result.first)',
                   'bot->history,std::max(.01,part-review_budget),rounds,!rounds,deadline);\n                        choice=uci(result.first)')
    anchor = '                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}'
    text = replace(text, anchor, anchor+'''
                        if(review_budget>0. && !replace && scanned==current && choice==uci(actions[searched]) &&
                           capture_review::ordinary_capture(bot->belief.states.front(),actions[searched])){
                            const double review_start=now();
                            auto proposal=capture_review::compare(bot->belief,bot->search->review_roots,actions,value,
                                whole,searched,review_seen,opt.seed^(uint64_t(seq)*0x9e3779b97f4a7c15ULL),
                                std::min(deadline-.05,review_start+review_budget));
                            m.flag("captureReviewComplete",proposal.complete);
                            m.set("captureReviewDraws",proposal.draws);
                            m.set("captureReviewRootLoss",proposal.searched);
                            m.set("captureReviewWiderLoss",proposal.wider);
                            m.set("captureReviewSeconds",now()-review_start);
                            if(proposal.pick!=searched){
                                m.text("captureReviewOrdinary",choice);
                                m.text("captureReviewAlternative",uci(actions[proposal.pick]));
                                if(review_mode==2)choice=uci(actions[proposal.pick]);
                            }
                        }''')
    brain.write_text(text)
    launch = package / 'launch.py'
    text = launch.read_text().replace('fogitos-v11-rc12c', 'fogitos-v11-rc15').replace('Fogitos v11-rc12c','Fogitos v11-rc15')
    launch.write_text(replace(text,'    "FOW_CASTLE_NO_PV": "1",','    "FOW_CASTLE_NO_PV": "1",\n    "FOW_CAPTURE_REVIEW": "2",'))
    with (package/'README.md').open('a') as f:
        f.write('\n## Fogitos v11-RC15 · experimental capture review\n\n'
                'Built on castling-fixed RC12c with the ordinary clock. A short tactical search compares '
                'hidden recaptures over the private belief with those represented at the search roots. '
                'Set FOW_CAPTURE_REVIEW=0 to disable it, 1 for diagnostics or 2 to enable it. '
                'Qualification results are recorded in the study ledger.\n')
