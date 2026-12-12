// Exercise the native allocator on small decision trees whose information values are known.
#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

const std::vector<Move> menu={parse_move("a2a3"),parse_move("b2b3")};
NodePtr fixture(bool turn,Hist history) {
    auto n=std::make_shared<Node>();
    n->board.turn=turn;
    n->board.fullmove=1;
    n->histories[turn]=history;
    n->trail=std::make_shared<Trail>(Trail{n->board,{},0});
    return n;
}
NodePtr decision(bool turn, Hist history, double left, double right) {
    auto n=fixture(turn,history);
    n->info=std::make_shared<Info>(Identity{turn,history},menu);
    for (double v:{left,right}) {
        auto leaf=fixture(!turn,0);
        leaf->reply_initial_value=v;
        n->children.push_back(leaf);
    }
    return n;
}
void check_close(double a,double b){assert(std::abs(a-b)<1e-10);}

int main() {
    initialize();
    Recall recall;
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    RNG rng(123);
    Search s(true,recall,evaluators,rng);
    s.actual=std::make_shared<Info>(Identity{true,11},menu);
    auto root=fixture(true,11);
    root->histories[false]=25;
    auto left=decision(false,41,-1.,1.),right=decision(false,42,1.,-1.);
    root->children={left,right};
    Group group;
    group.prior=1.;
    group.roots.emplace_back(root);
    group.chance={1.};
    s.groups={group};
    auto run=[&](){s.begin_reply_allocation(true,infinity);s.build_reply_targets(infinity);};
    run();
    check_close(s.reply_gain[false],1.);
    check_close(s.reply_gain[true],0.);
    assert(s.reply_targets.size()==2);
    // Pooling the two views creates one equal-valued coarse action. Knowing
    // the view switches the optimal reply in the second branch.
    check_close(s.reply_flat[0],.5);check_close(s.reply_flat[1],.5);
    check_close(s.reply_weighted[0],0.);check_close(s.reply_weighted[1],1.);
    right->histories[false]=41;
    run(); assert(s.reply_targets.empty());
    right->histories[false]=42;
    right->info->actions[0]=parse_move("c2c3");
    run(); assert(s.reply_targets.empty());
    right->info->actions=menu;
    for(auto& branch:{left,right}) {
        branch->children[0]=decision(true,61,1.,-1.);
        branch->children[1]=decision(true,62,-1.,1.);
    }
    run();check_close(s.reply_gain[true],1.);
    for(auto& branch:{left,right}) branch->info->rm.strategy={1.,0.};
    run();check_close(s.reply_gain[true],0.);
    s.groups[0].roots[0].fresh=true;
    run();assert(s.reply_targets.empty());
    s.groups[0].roots[0].fresh=false;root->board.fullmove=4;
    run();assert(s.reply_targets.empty());
    std::cout<<"Passed distinguishing sightings, common legal menus, both utility signs, opponent reply reach and incomplete histories.\n";
}
