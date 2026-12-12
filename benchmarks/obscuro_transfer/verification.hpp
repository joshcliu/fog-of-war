// Search members; prepare once on the solver thread before workers start.
// The sample guides expansion only. CFR chance and the commit rule stay intact.
bool verify_replies=false;
size_t scan_boards=0,lead_losses=0,alternative_losses=0,queued_replies=0,verified_replies=0;
std::string preliminary_move,alternative_move;
std::vector<NodePtr> reply_queue;
static bool exposed(const State& s,Move move) {
    auto child=::apply(s,move);
    U king=child.pieces[5]&child.colors[s.turn];
    return king && (child.pieces[5]&child.colors[!s.turn]) && attacked(child,__builtin_ctzll(king),!s.turn);
}

void prepare_verification(const Pool& pool,Hist history,double deadline) {
    reply_queue.clear();
    scan_boards=lead_losses=alternative_losses=queued_replies=verified_replies=0;
    alternative_move.clear();
    const auto& menu=actual->actions;
    auto& policy=actual->rm.strategy;
    size_t leader=std::max_element(policy.begin(),policy.end())-policy.begin();
    preliminary_move=uci(menu[leader]);
    std::vector<size_t> losses(menu.size());
    RNG diagnostic(pool.overflow_seed ^ (generation*0xd6e8feb86659fd93ULL));
    for(auto i:sample_indices(pool.states.size(),std::min(size_t(1024),pool.states.size()),diagnostic)){
        if(now()>=deadline)break;
        for(size_t a=0;a<menu.size();a++)losses[a]+=exposed(pool.states[i],menu[a]);
        scan_boards++;
    }
    size_t alt=leader;
    for(size_t a=0;a<menu.size();a++){
        if(losses[a]<losses[alt] || (losses[a]==losses[alt] && actual->cf_values[a]>actual->cf_values[alt]))
            alt=a;
    }
    lead_losses=losses[leader];alternative_losses=losses[alt];
    if(losses[alt]>=losses[leader])return;
    alternative_move=uci(menu[alt]);
    // Random order avoids giving the first retained lineage every opportunity.
    for(auto i:sample_indices(roots.size(),std::min(roots.size(),size_t(1024)),diagnostic)){
        if(now()>=deadline || reply_queue.size()>=64)break;
        const auto& node=roots[i].node;
        if(node->histories[me]!=history)continue;
        const auto& lead=node->children[leader];
        const auto& other=node->children[alt];
        // The terminal capture already has its exact payoff. Spend the work
        // finding how the opponent can reply on the other, still live, branch.
        if(lead->terminal && lead->value<0 && !other->terminal && other->children.empty())reply_queue.push_back(other);
        else if(other->terminal && other->value<0 && !lead->terminal && lead->children.empty())reply_queue.push_back(lead);
    }
    queued_replies=reply_queue.size();
}
