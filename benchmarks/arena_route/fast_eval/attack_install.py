"""Worker fast65: the tree's opponent answers a king attack it cannot see as arena bots do.

  python attack_install.py WORKER_DIR [--check]

Applied after piece_install.py (fast64).

Why. On the true board our games offer an unseen attack on the enemy king on about five turns a game (a move
after which a man of ours could take the king and the opponent cannot see that man); we make 0.5 to 0.8 of them
a game, and after those the opponent leaves its king there about one time in five (v11's settings 22%, fresh
roots with the priced choice 21%; arena bots 22.8% over 2,968 such positions). The search gives such a move no
credit: every root board has our men where they stand, so the tree's opponent knows the attacker and parries.
The mix of fast62/63 was meant to supply the real chance, but it does not: the model at a node adds the engine
terms on the children's values, and a reply that leaves the king is a lost child (value -1, the capped
shortfall, not best), which takes e^-5.6 off it on top of the table's own weight for such moves; all that is
left is the 10% even spread, so with the mix at 0.3 the tree sees the king left about 2% of the time.

What. FOW_MODEL_ATTACK=x (0 to 1, default 0 = unchanged). An opponent node counts as attacked blind when 40% or
more of its moves leave its king capturable only by men it cannot see (the table's own feature, the definition
the rate above was measured with). At such a node
  - the engine terms read those moves at the mean value of the node's other moves (the opponent's engine does
    not know the king is lost; the table's fitted weight for such moves stays), and
  - the model's share of the opponent's play is the larger of FOW_MODEL_MIX and x.
So with FOW_MODEL_MIX unset and x = 1 the opponent of the tree is unchanged everywhere except where it is
attacked blind, and there it plays the fitted model: it parries as often as arena bots do. Each node carries its
own share (set when it is expanded). With x unset the worker is fast64.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    std::vector<float> model;      // the move model\'s probability of each action here (opponent nodes, when the mix is on)\n',
     '    std::vector<float> model;      // the move model\'s probability of each action here (opponent nodes, when the mix is on)\n'
     '    float mix=0.f;                 // share of the opponent\'s play taken from the model at this node\n', 1),
    ('inline bool model_mixed(const Node& node){return tree_model_mix>0.&&node.info->player!=tree_model_me&&node.model.size()==node.children.size();}',
     'inline bool model_mixed(const Node& node){return node.mix>0.f&&node.info->player!=tree_model_me&&node.model.size()==node.children.size();}', 1),
    ('    for(size_t a=0;a<blend.size();a++)blend[a]=(1.-tree_model_mix)*p[a]+tree_model_mix*node.model[a];',
     '    for(size_t a=0;a<blend.size();a++)blend[a]=(1.-node.mix)*p[a]+node.mix*node.model[a];', 1),
    ('        const double p=mixed?(1.-tree_model_mix)*node->info->rm.strategy[i]+tree_model_mix*share[i]:node->info->rm.strategy[i];',
     '        const double p=mixed?(1.-node->mix)*node->info->rm.strategy[i]+node->mix*share[i]:node->info->rm.strategy[i];', 1),
    ('            const double pa=mixed?(1.-tree_model_mix)*p[a]+tree_model_mix*share[a]:p[a];',
     '            const double pa=mixed?(1.-node->mix)*p[a]+node->mix*share[a]:p[a];', 1),
    ('double model_mix=0.;float model_even=.1f;uint64_t model_nodes=0;',
     'double model_mix=0.,model_attack=0.;float model_even=.1f;uint64_t model_nodes=0,model_attack_nodes=0;', 1),
    ('        if(!model_table||model_mix<=0.||node->board.turn==me||n<2||n>256)return;\n'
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
     '        model_nodes++;\n',
     '        if(!model_table||(model_mix<=0.&&model_attack<=0.)||node->board.turn==me||n<2||n>256)return;\n'
     '        const State& s=node->board;const auto& list=node->info->actions;\n'
     '        policy::Context context(s,node->arrived);\n'
     '        // With only the attack share set, a model is needed where the mover\'s king is attacked and nowhere else.\n'
     '        if(model_mix<=0.&&!context.king_attacked)return;\n'
     '        float z[256],v[256],base[256],best=-2.f,top=-1e30f,total=0.f,open_sum=0.f;bool blind[256];size_t blinds=0,open=0;\n'
     '        for(size_t i=0;i<n;i++){\n'
     '            int f[policy::SLOTS];policy::features(s,context,list[i],f);\n'
     '            base[i]=model_table->score(f);blind[i]=f[policy::SLOTS-1]==policy::K0+1;   // leaves the king to men the mover cannot see\n'
     '            v[i]=float(-node->children[i]->value);                                     // the mover is the opponent\n'
     '            if(blind[i])blinds++;else{open_sum+=v[i];open++;}\n'
     '        }\n'
     '        // Attacked blind: 40% or more of the moves leave the king to unseen men. The mover\'s engine does not know\n'
     '        // those moves lose the king, so its terms read them at the mean value of the other moves.\n'
     '        const bool attack=model_attack>0.&&blinds*5>=n*2;\n'
     '        if(attack){const float typical=open?open_sum/float(open):0.f;for(size_t i=0;i<n;i++)if(blind[i])v[i]=typical;}\n'
     '        node->mix=float(attack?std::max(model_mix,model_attack):model_mix);\n'
     '        if(node->mix<=0.f)return;\n'
     '        for(size_t i=0;i<n;i++)best=std::max(best,v[i]);\n'
     '        for(size_t i=0;i<n;i++){\n'
     '            z[i]=base[i]+model_terms[0]*v[i]+model_terms[1]*std::min(best-v[i],.3f)\n'
     '                +model_terms[2]*(v[i]>=best-1e-6f?1.f:0.f)+model_terms[3]*(v[i]>=best-.03f?1.f:0.f);\n'
     '            top=std::max(top,z[i]);\n'
     '        }\n'
     '        for(size_t i=0;i<n;i++){z[i]=std::exp(z[i]-top);total+=z[i];}\n'
     '        node->model.resize(n);\n'
     '        for(size_t i=0;i<n;i++)node->model[i]=(1.f-model_even)*z[i]/total+model_even/float(n);\n'
     '        model_nodes++;if(attack)model_attack_nodes++;\n', 1),
    ('model_table=o.model_table;model_mix=o.model_mix;', 'model_table=o.model_table;model_mix=o.model_mix;model_attack=o.model_attack;', 1),
    ('m.set("modelNodes",double(model_nodes));',
     'm.set("modelNodes",double(model_nodes));m.set("modelAttack",model_attack);m.set("modelAttackNodes",double(model_attack_nodes));', 1),
]
BRAIN = [
    ('        const double model_cut=std::max(0.,setting("FOW_MODEL_CUT",.05));',
     '        const double model_cut=std::max(0.,setting("FOW_MODEL_CUT",.05));\n'
     '        const double model_attack=std::min(1.,std::max(0.,setting("FOW_MODEL_ATTACK",0.)));', 1),
    ('                        if(model_mix>0.&&move_table.ready()){',
     '                        if((model_mix>0.||model_attack>0.)&&move_table.ready()){', 1),
    ('bot->search->model_mix=model_mix;', 'bot->search->model_mix=model_mix;bot->search->model_attack=model_attack;', 1),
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
    print('fast65 edits written')


if __name__ == '__main__':
    main()
