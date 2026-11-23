namespace response_model {
using Features=std::array<double,11>;
struct Example {
    Features features{};
    std::vector<bool> blind;
    bool eligible=false;
};
inline double logit(double p) {
    p=std::clamp(p,1e-6,1.-1e-6);
    return std::log(p/(1.-p));
}
inline Example describe(const State& parent, Move move, const State& child, std::string* likely=nullptr) {
    Example row;
    if(terminal(child)) return row;
    const bool side=child.turn;
    const auto menu=actions(child);
    const auto view=observation(child,side);
    const U seen=visible(child,side);
    const U prior=visible(parent,side);
    std::vector<U> threats;
    size_t safe=0,count=0;
    for(auto reply:menu) {
        const State after=::apply(child,reply);
        const U king=after.colors[side]&after.pieces[5];
        if(!king)return row;
        const U src=hidden_reply::attackers(after,__builtin_ctzll(king),!side);
        threats.push_back(src);
        row.blind.push_back(src && !(src&seen));
        safe+=!src;
        count+=row.blind.back();
    }
    if(!safe || !count)return row;
    row.eligible=true;
    const Vec probabilities=private_reply::policy(view,side,menu,private_reply::reply_logits,private_reply::reply_context);
    double mass=0.,best=-1.;
    auto& x=row.features;
    for(size_t j=0;j<menu.size();++j)if(row.blind[j]){
        const auto reply=menu[j];
        const double p=probabilities[j];
        mass+=p;
        if(likely && p>best){best=p;*likely=uci(reply);}
        x[3]+=p*(child.kind(reply.from)==5);
        const int target=child.kind(reply.to);
        const bool ep=child.kind(reply.from)==0 && reply.from%8!=reply.to%8 && target<0;
        x[4]+=p*(target>=0 || ep);
        x[5]+=p*(target==3 || target==4);
        x[6]+=p*(threats[j]==bit(move.to));
        // Only credit a sighting of the actual attacker on its former square.
        // An unseen replacement on a previously seen empty square is not a sighting.
        U previously=prior&parent.colors[!side];
        U stationary=threats[j]&~bit(move.to);
        bool saw=(stationary&previously) || ((threats[j]&bit(move.to)) && (previously&bit(move.from)));
        x[7]+=p*saw;
    }
    x[0]=logit(mass);
    x[1]=double(count)/menu.size();x[2]=double(safe)/menu.size();
    for(size_t j=3;j<=7;++j)x[j]/=mass;
    x[8]=attacked(child,__builtin_ctzll(child.colors[side]&child.pieces[5]),!side);
    x[9]=double(__builtin_popcountll(seen))/64;
    x[10]=std::min(80,ply(child)/2+1)/80.;
    return row;
}
}
