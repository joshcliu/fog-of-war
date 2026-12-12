#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>

using namespace obscuro;

size_t action_index(const NodePtr& node, Move move) {
    for(size_t i=0;i<node->info->actions.size();++i) {
        if(uci(node->info->actions[i])==uci(move))return i;
    }
    throw std::runtime_error("Expected action missing from full legal menu: "+uci(move));
}

void exercise(bool white) {
    const auto board=from_fen(white?"6r1/1B6/7k/8/8/R7/8/4K3 w - - 0 24"
                                    :"4k3/8/r7/8/8/7K/1b6/6R1 b - - 0 24");
    const auto landing=parse_move(white?"a3a8":"a6a1");
    const auto capture=parse_move(white?"g8a8":"g1a1");
    const auto retake=parse_move(white?"b7a8":"b2a1");
    const auto after=::apply(board,landing);
    assert(Search::quiet_attackers(board,landing,after)==bit(capture.from));

    auto without_attacker=board;
    without_attacker.erase(capture.from);
    assert(observation(without_attacker,white)==observation(board,white));
    assert(Search::quiet_attackers(without_attacker,landing,::apply(without_attacker,landing))==0);
    auto occupied=board;
    occupied.put(landing.to,1,!white);
    assert(Search::quiet_attackers(occupied,landing,::apply(occupied,landing))==0);
    auto visible_attacker=board;
    // A friendly rook on the g-file sees the rival rook before we choose.
    visible_attacker.put(white?6:62,3,white);
    assert((::visible(visible_attacker,white)&bit(capture.from))!=0);
    assert(Search::quiet_attackers(visible_attacker,landing,::apply(visible_attacker,landing))==0);

    Recall recall;
    RNG rng(941);
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    evaluators.push_back(std::make_unique<Evaluator>("",true));
    auto& evaluator=*evaluators.front();
    Search search(white,recall,evaluators,rng);
    auto root=search.leaf(board,{0,0});
    assert(search.expand(root,evaluator));
    search.actual=root->info;
    const auto idx=action_index(root,landing);
    search.actual->rm=PRM(root->children.size(),int(idx));
    root->fresh=false;
    Group group;
    group.roots.emplace_back(root);
    group.chance={1.};group.reach=1.;
    search.groups.push_back(std::move(group));
    search.selector=std::make_shared<Info>(Identity{!white,0},std::vector<Move>(1));

    assert(!search.quiet_target(root,0));
    search.quiet_frontier=true;
    assert(!search.quiet_target(root,1));
    search.expand_once(evaluator,rng,white);
    auto reply=root->children[idx];
    assert(search.quiet_replies==1 && search.quiet_responses==0 && search.quiet_published==1);
    assert(reply->info->player!=white && reply->children.size()==actions(after).size());
    auto response=reply->children[action_index(reply,capture)];
    assert(response->children.empty());

    // Exercise the production batch selector and publisher on the response.
    search.step=8;
    assert(search.pick_leaf(rng,white,Vec{1.})==response);
    Search::Pending item;
    item.node=response;
    response->expanding=true;
    item.list=actions(response->board);
    for(auto move:item.list) {
        State child=::apply(response->board,move);
        item.events.push_back({"a:"+uci(move),"o:"+observation(child,false),"o:"+observation(child,true)});
        item.boards.push_back(child);
    }
    item.values=evaluator.children(response->board,item.list,item.boards,infinity);
    item.valued=true;
    std::vector<Search::Pending> batch;
    batch.push_back(std::move(item));
    search.publish(batch);
    assert(batch.empty() && search.quiet_responses==1 && search.quiet_published==2);
    assert(response->info->player==white && response->children.size()==actions(response->board).size());
    assert(response->children[action_index(response,retake)]->board.kind(landing.to)==2);
    assert(search.quiet_requested.empty() && search.quiet_followup.empty());

    auto preferred=root->info->rm.strategy;
    assert(preferred[idx]==1.);
    search.quiet_replies=64;
    assert(!search.quiet_target(root,16));
    // Fix a positive opponent reach for the response infoset in this synthetic
    // traversal. Both players' real search distributions are untouched above.
    reply->info->rm=PRM(reply->children.size(),int(action_index(reply,capture)));
    cfr_pass({{root,1.}},white,white);
    assert(response->info->rm.updates==1);
}

int main() {
    initialize();
    exercise(true);
    exercise(false);
}
