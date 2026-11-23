namespace decoys {
struct Audit {
    Vec raw, adjusted;
    std::vector<bool> blind;
    size_t aliases=0, safe=0;
};
// Every sibling shares this hypothetical root and the defender's simulated prior history.
inline Audit forecast(const State& parent, Move our_move) {
    const State actual=::apply(parent,our_move);
    const bool defender=actual.turn;
    const auto menu=actions(actual);
    Audit result;
    if(terminal(actual) || menu.size()<2) return result;
    const auto view=observation(actual,defender);
    const U visible_squares=visible(actual,defender);
    bool any=false;
    for(auto reply:menu) {
        const State after=::apply(actual,reply);
        const int king=__builtin_ctzll(after.colors[defender]&after.pieces[5]);
        const U src=hidden_reply::attackers(after,king,!defender);
        result.blind.push_back(src && !(src&visible_squares));
        any|=result.blind.back();
        result.safe+=!src;
    }
    if(!any || !result.safe) return result;
    result.raw=private_reply::policy(view,defender,menu,private_reply::reply_logits,private_reply::reply_context);
    Vec danger(menu.size());
    for(auto other:actions(parent)) {
        const State sibling=::apply(parent,other);
        if(terminal(sibling) || observation(sibling,defender)!=view)continue;
        const auto theirs=actions(sibling);
        // The protocol can reveal legal actions beyond the square mask (e.g. castling).
        if(theirs.size()!=menu.size() || !std::equal(theirs.begin(),theirs.end(),menu.begin(),
            [](Move a,Move b){return a.from==b.from && a.to==b.to && a.promotion==b.promotion;}))continue;
        ++result.aliases;
        for(size_t j=0;j<menu.size();++j) danger[j]+=!survived(::apply(sibling,menu[j]),defender);
    }
    result.adjusted=result.raw;
    if(result.aliases>1) {
        double sum=0.;
        for(size_t i=0;i<menu.size();++i){
            const double safe=1.-danger[i]/(result.aliases+2.);
            result.adjusted[i]*=.10+.90*safe*safe;
            sum+=result.adjusted[i];
        }
        for(double& p:result.adjusted)p/=sum;
    }
    return result;
}
}
