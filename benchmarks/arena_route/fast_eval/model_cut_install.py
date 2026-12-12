"""Worker fast63: the model's unlikely moves in the tree are stood for by one of them, drawn at each visit.

  python model_cut_install.py WORKER_DIR [--check]

Applied after model_install.py (fast62).

With FOW_MODEL_MIX on, fast62 gives every opponent move a positive chance, so the pass that updates our regrets
and the pass that reads a root group's value walk the whole tree instead of the part the opponent's own strategy
keeps: measured in a smoke game, a solver iteration took 1.6 to 1.8 times as long (0.0122 s against 0.0073 s at
250,000 to 400,000 nodes) and a search made half as many iterations.

FOW_MODEL_CUT=c (default 0.05): at each visit of an opponent node in those two passes, a model move with a
chance of c or more keeps its chance; the moves below c give their whole chance to one of them, drawn in
proportion to their chances, afresh at every visit. The expected weight of every move is unchanged (the passes
see the same model on average), and the walk is the opponent's own moves, the model's likely moves and one more.
The unlikely moves must not simply be dropped: together they hold the mistakes the mix is there for (under a king
attack the mover cannot see, arena bots leave the king capturable 23% of the time, spread over many moves of a
percent each). FOW_MODEL_CUT=0 is fast62 exactly (every move keeps its chance); above 1 every model move is drawn.
The walk that picks a leaf to expand uses the full blend as before.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('inline double tree_model_mix=0.;inline bool tree_model_me=true;\n',
     'inline double tree_model_mix=0.;inline bool tree_model_me=true;\n'
     'inline double tree_model_cut=0.;   // model moves with a smaller chance are stood for by one of them, drawn at each visit\n'
     'inline thread_local uint64_t tree_model_dice=0x853c49e6748fea9bULL;\n'
     'inline double model_uniform(){\n'
     '    uint64_t x=tree_model_dice;x^=x>>12;x^=x<<25;x^=x>>27;tree_model_dice=x;\n'
     '    return double((x*0x2545F4914F6CDD1DULL)>>11)*(1./9007199254740992.);\n'
     '}\n'
     '// The model\'s share of each move at one visit (at most 256 moves, as set_model allows).\n'
     'inline void model_shares(const Node& node,double* out){\n'
     '    const size_t n=node.model.size();double tail=0.;size_t pick=n;\n'
     '    for(size_t a=0;a<n;a++){\n'
     '        const double q=node.model[a];\n'
     '        if(q>=tree_model_cut){out[a]=q;continue;}\n'
     '        out[a]=0.;\n'
     '        if(q>0.){tail+=q;if(model_uniform()*tail<q)pick=a;}\n'
     '    }\n'
     '    if(pick<n)out[pick]=tail;\n'
     '}\n', 1),
    ('    double result=0.;const bool mixed=model_mixed(*node);\n'
     '    for(size_t i=0;i<node->children.size();i++){\n'
     '        const double p=mixed?(1.-tree_model_mix)*node->info->rm.strategy[i]+tree_model_mix*node->model[i]:node->info->rm.strategy[i];\n',
     '    double result=0.;const bool mixed=model_mixed(*node);\n'
     '    double share[256];if(mixed)model_shares(*node,share);\n'
     '    for(size_t i=0;i<node->children.size();i++){\n'
     '        const double p=mixed?(1.-tree_model_mix)*node->info->rm.strategy[i]+tree_model_mix*share[i]:node->info->rm.strategy[i];\n', 1),
    ('        double result=0.;const bool mixed=player==me&&model_mixed(*node);\n'
     '        for(size_t a=0;a<p.size();a++){\n'
     '            const double pa=mixed?(1.-tree_model_mix)*p[a]+tree_model_mix*node->model[a]:p[a];\n',
     '        double result=0.;const bool mixed=player==me&&model_mixed(*node);\n'
     '        double share[256];if(mixed)model_shares(*node,share);\n'
     '        for(size_t a=0;a<p.size();a++){\n'
     '            const double pa=mixed?(1.-tree_model_mix)*p[a]+tree_model_mix*share[a]:p[a];\n', 1),
    ('m.set("modelMix",model_mix);', 'm.set("modelMix",model_mix);m.set("modelCut",tree_model_cut);', 1),
]
BRAIN = [
    ('        const double model_mix=std::min(1.,std::max(0.,setting("FOW_MODEL_MIX",0.)));',
     '        const double model_mix=std::min(1.,std::max(0.,setting("FOW_MODEL_MIX",0.)));\n'
     '        const double model_cut=std::max(0.,setting("FOW_MODEL_CUT",.05));', 1),
    ('tree_model_mix=model_mix;tree_model_me=side;', 'tree_model_mix=model_mix;tree_model_me=side;tree_model_cut=model_cut;', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad, texts = 0, {}
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        texts[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in texts.items():
        (native / name).write_text(text)
    print('fast63 edits written')


if __name__ == '__main__':
    main()
