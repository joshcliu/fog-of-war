"""Worker fast92: leaf values learned from the results of fog games (FOW_FOG_VALUE=b, 0 = off).

  python fogvalue_install.py WORKER_DIR [--check]

Applied after slip_install.py (worker fast91). Writes native/fog_value.hpp, edits search.hpp and brain.cpp; changes
nothing unless FOW_FOG_VALUE is set.

Why (2026-12-10; fog_value/fit3.py, GREEK_GIFT_TALK.md of that evening). Every leaf is priced by an engine that plays
ordinary chess with the whole board in sight, as tanh(centipawns / 600). On 737 saved arena games that nobody fitted
anything on, that price tells the result with a log loss of 0.558; the same price put through 39 numbers fitted on
our own December games (33,000) and those against the board-told opponent (7,000) tells it with 0.537: the engine's
lead counts more when few men are left and less when many are, material counts more late, and fog terms (men in the
other side's sight, squares in sight, hanging men, an attack on the king that its owner cannot see).

What. A leaf worth v (engine, our side) becomes (1 - b) v + b tanh(z / 2), z the fitted log odds. FOW_FOG_FORM=2 uses
the form without fog terms (rescaling, material and tempo only). Where the unanswered check (FOW_SLIP) already pays
for our unseen attack on their king, z leaves its own term for it out. Terminal leaves are untouched. Metric fogLeaves.

--check only reports whether every edit applies.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ['lg', 'tempo', 'tempo_stage', 'lg2', 'lg2_stage', 'vis_lg'] + ['n' + c for c in 'PNBRQ'] + ['n' + c + '_st' for c in 'PNBRQ'] + [
    'check_seen', 'check_unseen', 'check_unseen_lg', 'check_seen_lg', 'vis', 'vis_st'] + ['seen' + c for c in 'PNBRQK'] + ['seenK_st', 'seenQ_st'] + [
    'hang' + c for c in 'PNBRQ'] + ['hangQ_st', 'hangR_st', 'ring_att', 'ring_att_st']

HEADER = '''// Leaf value learned from the results of fog games. Written by fast_eval/fogvalue_install.py; weights fitted by
// fog_value/fit3.py. Read there what the numbers are.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace obscuro {
constexpr int fog_terms=39;
inline constexpr double fog_weights[2][fog_terms]={{%s},{%s}};

inline U fog_attack_map(const State& s,bool side) {
    const U own=s.colors[side],occupied=s.occupied();U out=0;
    for(U b=s.pieces[0]&own;b;)out|=pawns[side][pop(b)];
    for(U b=s.pieces[1]&own;b;)out|=knights[pop(b)];
    for(U b=s.pieces[2]&own;b;)out|=slides(pop(b),occupied,true,false);
    for(U b=s.pieces[3]&own;b;)out|=slides(pop(b),occupied,false,true);
    for(U b=s.pieces[4]&own;b;)out|=slides(pop(b),occupied,true,true);
    for(U b=s.pieces[5]&own;b;)out|=kings[pop(b)];
    return out;
}

// The terms for the side to move, from the engine's value for that side.
inline std::array<double,fog_terms> fog_value_terms(const State& s,double value) {
    std::array<double,fog_terms> x{};
    const bool m=s.turn,o=!m;
    auto count=[](U b){return double(__builtin_popcountll(b));};
    const double v=std::max(-.9993,std::min(.9993,value)),lg=2.*std::atanh(v);
    const U mine=s.colors[m],theirs=s.colors[o],vo=::visible(s,m),vt=::visible(s,o),ao=fog_attack_map(s,m),at=fog_attack_map(s,o);
    static constexpr double price[5]={1.,3.,3.,5.,9.};
    double men=0.;
    for(int p=0;p<5;p++)men+=price[p]*count(s.pieces[p]&(mine|theirs));
    const double stage=men/78.,lg2=std::max(-2.,std::min(2.,lg));
    x[0]=lg;x[1]=1.;x[2]=stage;x[3]=lg2;x[4]=lg2*stage;x[5]=lg*(count(vo)+count(vt))/60.;
    for(int p=0;p<5;p++){x[6+p]=count(s.pieces[p]&mine)-count(s.pieces[p]&theirs);x[11+p]=x[6+p]*stage;}
    const U king=s.pieces[5]&mine,other=s.pieces[5]&theirs;
    if(king){
        const int k=__builtin_ctzll(king);const U occupied=s.occupied();
        const U attackers=((pawns[m][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|
            (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|(slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;
        if(attackers){if(attackers&vo){x[16]=1.;x[19]=lg;}else{x[17]=1.;x[18]=lg;}}
    }
    x[20]=(count(vo)-count(vt))/10.;x[21]=x[20]*stage;
    for(int p=0;p<6;p++)x[22+p]=count(s.pieces[p]&mine&vt)-count(s.pieces[p]&theirs&vo);
    x[28]=x[27]*stage;x[29]=x[26]*stage;
    for(int p=0;p<5;p++)x[30+p]=count(s.pieces[p]&mine&at&~ao)-count(s.pieces[p]&theirs&ao&~at);
    x[35]=x[34]*stage;x[36]=x[33]*stage;
    if(king&&other)x[37]=count(kings[__builtin_ctzll(king)]&at)-count(kings[__builtin_ctzll(other)]&ao);
    x[38]=x[37]*stage;
    return x;
}

// `value`: the engine's, for `me`. `form` 1 = all terms, 2 = no fog terms. `paid`: our unseen attack on the king of the
// side to move is already paid for elsewhere.
inline double fog_value(const State& s,bool me,double value,double blend,int form,bool paid) {
    const double sign=s.turn==me?1.:-1.;
    auto x=fog_value_terms(s,value*sign);
    if(paid&&s.turn!=me)x[17]=x[18]=0.;
    const double* w=fog_weights[form==2?1:0];double z=0.;
    for(int i=0;i<fog_terms;i++)z+=w[i]*x[i];
    const double learned=sign*std::tanh(.5*z);
    return std::max(-.999,std::min(.999,(1.-blend)*value+blend*learned));
}
}
'''

SEARCH = [
    ("    double leaf_silent=0.;double gadget_kl=0.;\n",
     "    double leaf_silent=0.;double gadget_kl=0.;\n"
     "    double fog_blend=0.;int fog_form=1;std::atomic<size_t> fog_leaves{0};   // fast92: leaf values learned from fog games\n", 1),
    ("leaf_silent=o.leaf_silent;", "leaf_silent=o.leaf_silent;fog_blend=o.fog_blend;fog_form=o.fog_form;", 1),
    ("                double leaf=values[i]*(me?1:-1);\n",
     "                double leaf=values[i]*(me?1:-1);\n"
     "                if(fog_blend>0.){leaf=fog_value(boards[i],me,leaf,fog_blend,fog_form,slip_on&&leaf_silent>0.);fog_leaves.fetch_add(1,std::memory_order_relaxed);}   // fast92\n", 1),
    ("                double worth=item.values[i]*(me?1:-1);\n",
     "                double worth=item.values[i]*(me?1:-1);\n"
     "                if(fog_blend>0.){worth=fog_value(item.boards[i],me,worth,fog_blend,fog_form,slip_on&&leaf_silent>0.);fog_leaves.fetch_add(1,std::memory_order_relaxed);}   // fast92\n", 1),
    ('        if(slip_on)m.set("slipNodes",slip_made.load());\n',
     '        if(slip_on)m.set("slipNodes",slip_made.load());\n'
     '        if(fog_blend>0.)m.set("fogLeaves",fog_leaves.load());\n', 1),
]

BRAIN = [
    ('        const bool slip_on=setting("FOW_SLIP",0.)>0.;\n',
     '        const bool slip_on=setting("FOW_SLIP",0.)>0.;\n'
     '        // fast92 (fast_eval/fogvalue_install.py): share of a leaf\'s value taken from the fit to fog games\' results; form 2\n'
     '        // is the fit without fog terms.\n'
     '        const double fog_blend=std::max(0.,std::min(1.,setting("FOW_FOG_VALUE",0.)));const int fog_form=int(setting("FOW_FOG_FORM",1.));\n', 1),
    ('bot->search->slip_on=slip_on;', 'bot->search->slip_on=slip_on;bot->search->fog_blend=fog_blend;bot->search->fog_form=fog_form;', 1),
]


def apply(path, edits):
    text = path.read_text()
    bad = 0
    for old, new, count in edits:
        if text.count(old) != count:
            bad += 1
            print(f'{path.name}: {text.count(old)} matches (wanted {count}) for {old[:90]!r}')
        text = text.replace(old, new)
    return text, bad


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    weights = json.loads((HERE / 'fog_weights.json').read_text())
    if weights['names'] != NAMES:
        sys.exit('the weights file names other terms than this installer')
    search, bad1 = apply(native / 'search.hpp', SEARCH)
    brain, bad2 = apply(native / 'brain.cpp', BRAIN)
    anchor = '#include "fog_evaluator.hpp"\n'
    runtime = (native / 'runtime.hpp').read_text()
    bad3 = int(runtime.count(anchor) != 1)
    if bad1 + bad2 + bad3:
        sys.exit(f'{bad1 + bad2 + bad3} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    (native / 'fog_value.hpp').write_text(HEADER % tuple(','.join(f'{x:.6g}' for x in weights[k]) for k in ('fog', 'plain')))
    (native / 'runtime.hpp').write_text(runtime.replace(anchor, anchor + '#include "fog_value.hpp"\n'))
    (native / 'search.hpp').write_text(search)
    (native / 'brain.cpp').write_text(brain)
    print('fast92 fog value edits written')


if __name__ == '__main__':
    main()
