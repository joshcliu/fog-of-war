"""Worker fast62: inside the tree the opponent can take part of its play from the fitted move model.

  python model_install.py WORKER_DIR [--check]

Applied after castling_install.py, posterior_install.py, adjust_install.py and even_install.py (fast61).

Every root board has our men where they really stand, so the opponent of the tree knows them all and answers
each threat it could not see in a game. FOW_MODEL_MIX=m (0 to 1, default 0 = unchanged) makes it a restricted
response: when our side's regrets are updated, when a root group's value is read and when the tree is walked for
expansion, the opponent plays at each of its nodes (1-m) times its own regret-matching strategy plus m times the
move model's probabilities there. The opponent's own regrets are updated as before (its free part answers us as
well as it can). The model at a node is the one the belief uses: the table of move features plus the four engine
terms on the values of the node's children when it was expanded (from the mover's side, the search's units),
softmax, with FOW_POLICY_MIX of an even spread. It is computed once, when the node is expanded, and stays with
the node when a subtree is kept for the next search.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    # the node remembers the square the move into it landed on, and the model's probabilities of its moves
    ('    std::vector<NodePtr> children; // Empty means unexpanded.\n'
     '    std::unique_ptr<ThreatNode> threats;\n'
     '};',
     '    std::vector<NodePtr> children; // Empty means unexpanded.\n'
     '    std::unique_ptr<ThreatNode> threats;\n'
     '    std::vector<float> model;      // the move model\'s probability of each action here (opponent nodes, when the mix is on)\n'
     '    int arrived=-1;                // square the move into this node landed on\n'
     '};', 1),
    ('inline double value_visit(const NodePtr& node,double deadline,uint64_t& visited) {\n'
     '    if((++visited&1023)==0)check_time(deadline);\n'
     '    if(node->children.empty())return node->value;\n'
     '    double result=0.;\n'
     '    for(size_t i=0;i<node->children.size();i++)\n'
     '        if(node->info->rm.strategy[i]>0)result+=node->info->rm.strategy[i]*value_visit(node->children[i],deadline,visited);\n'
     '    return result;\n'
     '}',
     '// Restricted response: at the opponent\'s nodes part of its play can come from the fitted move model.\n'
     'inline double tree_model_mix=0.;inline bool tree_model_me=true;\n'
     'inline bool model_mixed(const Node& node){return tree_model_mix>0.&&node.info->player!=tree_model_me&&node.model.size()==node.children.size();}\n'
     'inline Vec model_walk(const Node& node,bool exploring){\n'
     '    const auto& p=node.info->rm.strategy;Vec blend(p.size());\n'
     '    for(size_t a=0;a<blend.size();a++)blend[a]=(1.-tree_model_mix)*p[a]+tree_model_mix*node.model[a];\n'
     '    return exploring?node.info->exploration(&blend):blend;\n'
     '}\n'
     'inline double value_visit(const NodePtr& node,double deadline,uint64_t& visited) {\n'
     '    if((++visited&1023)==0)check_time(deadline);\n'
     '    if(node->children.empty())return node->value;\n'
     '    double result=0.;const bool mixed=model_mixed(*node);\n'
     '    for(size_t i=0;i<node->children.size();i++){\n'
     '        const double p=mixed?(1.-tree_model_mix)*node->info->rm.strategy[i]+tree_model_mix*node->model[i]:node->info->rm.strategy[i];\n'
     '        if(p>0)result+=p*value_visit(node->children[i],deadline,visited);\n'
     '    }\n'
     '    return result;\n'
     '}', 1),
    ('        double result=0.;\n'
     '        for(size_t a=0;a<p.size();a++)if(p[a]>0)result+=p[a]*descend(node->children[a],reach*p[a]);\n'
     '        return result;',
     '        double result=0.;const bool mixed=player==me&&model_mixed(*node);\n'
     '        for(size_t a=0;a<p.size();a++){\n'
     '            const double pa=mixed?(1.-tree_model_mix)*p[a]+tree_model_mix*node->model[a]:p[a];\n'
     '            if(pa>0)result+=pa*descend(node->children[a],reach*pa);\n'
     '        }\n'
     '        return result;', 1),
    ('                    children.push_back(leaf(board,histories,node->trail));',
     '                    children.push_back(leaf(board,histories,node->trail));children.back()->arrived=list[child_index].to;', 1),
    ('                children.push_back(leaf(item.boards[i],histories,node->trail));',
     '                children.push_back(leaf(item.boards[i],histories,node->trail));children.back()->arrived=item.list[i].to;', 1),
    ('node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;',
     'node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;', 2),
    ('distribution=info.player==exploring?info.exploration():info.rm.strategy;',
     'distribution=model_mixed(*node)?model_walk(*node,info.player==exploring):(info.player==exploring?info.exploration():info.rm.strategy);', 2),
    ('    double roots_even=0.;   // share of the sampled part of the root draw that is spread evenly over the boards',
     '    double roots_even=0.;   // share of the sampled part of the root draw that is spread evenly over the boards\n'
     '    const policy::Table* model_table=nullptr;float model_terms[4]={0.f,0.f,0.f,0.f};double model_mix=0.;float model_even=.1f;uint64_t model_nodes=0;\n'
     '    // The move model\'s probabilities of the opponent\'s moves at a node that has just been expanded.\n'
     '    void set_model(const NodePtr& node){\n'
     '        const size_t n=node->children.size();\n'
     '        if(!model_table||model_mix<=0.||node->board.turn==me||n<2||n>256)return;\n'
     '        const State& s=node->board;const auto& list=node->info->actions;\n'
     '        policy::Context context(s,node->arrived);\n'
     '        float z[256],v[256],best=-2.f,top=-1e30f,total=0.f;\n'
     '        for(size_t i=0;i<n;i++){v[i]=float(-node->children[i]->value);best=std::max(best,v[i]);}   // the mover is the opponent\n'
     '        for(size_t i=0;i<n;i++){\n'
     '            int f[policy::SLOTS];policy::features(s,context,list[i],f);\n'
     '            z[i]=model_table->score(f)+model_terms[0]*v[i]+model_terms[1]*std::min(best-v[i],.3f)\n'
     '                +model_terms[2]*(v[i]>=best-1e-6f?1.f:0.f)+model_terms[3]*(v[i]>=best-.03f?1.f:0.f);\n'
     '            top=std::max(top,z[i]);\n'
     '        }\n'
     '        for(size_t i=0;i<n;i++){z[i]=std::exp(z[i]-top);total+=z[i];}\n'
     '        node->model.resize(n);\n'
     '        for(size_t i=0;i<n;i++)node->model[i]=(1.f-model_even)*z[i]/total+model_even/float(n);\n'
     '        model_nodes++;\n'
     '    }', 1),
    ('roots_even=o.roots_even;',
     'roots_even=o.roots_even;model_table=o.model_table;model_mix=o.model_mix;model_even=o.model_even;for(int k=0;k<4;k++)model_terms[k]=o.model_terms[k];', 1),
    ('m.set("rootsEven",roots_even);',
     'm.set("rootsEven",roots_even);m.set("modelMix",model_mix);m.set("modelNodes",double(model_nodes));', 1),
]
BRAIN = [
    ('        const double roots_even=setting("FOW_ROOTS_EVEN",0.);',
     '        const double roots_even=setting("FOW_ROOTS_EVEN",0.);\n'
     '        const double model_mix=std::min(1.,std::max(0.,setting("FOW_MODEL_MIX",0.)));', 1),
    ('bot->search->roots_even=roots_even;',
     'bot->search->roots_even=roots_even;\n'
     '                        if(model_mix>0.&&move_table.ready()){\n'
     '                            bot->search->model_table=&move_table;bot->search->model_mix=model_mix;bot->search->model_even=float(policy_mix);\n'
     '                            for(int k=0;k<4;k++)bot->search->model_terms[k]=engine_top>0?engine_terms[k]:0.f;\n'
     '                            tree_model_mix=model_mix;tree_model_me=side;\n'
     '                        }', 1),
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
    print('fast62 edits written')


if __name__ == '__main__':
    main()
