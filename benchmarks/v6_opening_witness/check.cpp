#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
#include "witness.hpp"
#include "ranking_checked.hpp"
int main(){
    initialize();
    const auto initial=Pool(true,1).states.front();
    int children=0,streams=0,negatives=0;
    moves(initial,true,[&](Move m){
        auto next=::apply(initial,m);if(!survived(next,true))return;
        ++children;
        if(uci(opening_witness(next).value())!=uci(m))throw std::runtime_error("wrong White move");
        for(bool side:{true,false}){
            auto root=std::make_shared<Node>();root->board=next;
            root->trail=std::make_shared<Trail>(Trail{next,{},0});
            std::string key;
            auto expected=observation(initial,side)+(side?"a"+uci(m):"")+"o"+observation(next,side);
            if(!lab::initial_history(root,side,key)||key!=expected)throw std::runtime_error("private witness mismatch");
            ++streams;
            // A physically possible test at the next ply still needs a real stored edge.
            bool checked=false;
            moves(next,false,[&](Move reply){
                if(checked)return;
                auto after=::apply(next,reply);if(!survived(after,false))return;
                auto tail=std::make_shared<Node>();tail->board=after;
                tail->trail=std::make_shared<Trail>(Trail{after,root->trail,1});
                auto answer=expected+(side?"":"a"+uci(reply))+"o"+observation(after,side);
                if(!lab::initial_history(tail,side,key)||key!=answer)throw std::runtime_error("lost later observation");
                tail->trail=std::make_shared<Trail>(Trail{after,{},0});
                if(lab::initial_history(tail,side,key))throw std::runtime_error("unverified two-ply history");
                ++negatives;checked=true;
            });
            if(!checked)throw std::runtime_error("fixture has no legal reply");
        }
        ++next.halfmove;
        if(opening_witness(next))throw std::runtime_error("accepted altered full-state key");
        ++negatives;
    });
    if(children!=20||streams!=40||negatives!=60)throw std::runtime_error("fixture coverage");
    std::cout<<"{\"boards\":"<<children<<",\"privateHistories\":"<<streams<<",\"rejected\":"<<negatives<<"}\n";
}
