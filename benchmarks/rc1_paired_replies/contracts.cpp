#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){
    initialize();
    State a=from_fen("k7/7r/8/8/8/8/8/4K3 w - - 0 1");
    State b=from_fen("k7/5r2/8/8/8/8/8/4K3 w - - 0 1");
    if(observation(a,true)!=observation(b,true))throw std::runtime_error("invalid private fixture");
    auto node=[](State board,Hist opponent_id){
        auto n=std::make_shared<Node>();n->board=board;n->histories[true]=opponent_id;return n;
    };
    auto base=node(a,33);base->children={node(b,44)};
    auto partner=node(b,33),false_recall=node(b,88),duplicate=node(a,33);
    auto parent=std::make_shared<Node>();
    parent->info=std::make_shared<Info>(Identity{false,27},std::vector<Move>(4));
    parent->info->rm.strategy={.30,.15,.45,.10};
    parent->children={base,partner,false_recall,duplicate};
    Group g;g.roots.emplace_back(parent);g.chance={1.};
    if(Search::missing_reply_world(g,base,false)!=partner)throw std::runtime_error("missing distinct compatible reply");
    partner->expanding=true;
    if(Search::missing_reply_world(g,base,false))throw std::runtime_error("duplicate expansion");
    partner->expanding=false;parent->info->rm.strategy[1]=0.;
    if(Search::missing_reply_world(g,base,false))throw std::runtime_error("zero reach selected");
}
