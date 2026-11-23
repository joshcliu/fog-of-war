int main() {
    initialize();
    const State bait = from_fen("4k3/8/4p3/3R4/8/8/8/K3R3 b - - 0 25");
    const State harmless = from_fen("4k3/8/4p3/3R4/8/8/8/K4R2 b - - 0 25");
    const State seen = from_fen("4k3/8/4p3/3R4/8/8/8/K3R2r b - - 0 25");
    const auto view = observation(bait,false);
    if (view!=observation(harmless,false) || view.at(4)!='?' || observation(seen,false).at(4)!='R') return 1;
    const auto menu=actions(bait);
    const auto probs=private_reply::policy(view,false,menu,private_reply::reply_logits,private_reply::reply_context);
    const auto blind=hidden_reply::assess(bait);
    double take=0.;
    for(size_t i=0;i<menu.size();++i) if(uci(menu[i])=="e6d5") {
        take=probs.at(i);
        if(survived(::apply(bait,menu[i]),false) || !survived(::apply(harmless,menu[i]),false))return 2;
    }
    if(!blind.safe || take<=0 || blind.mass+1e-12<take ||
       hidden_reply::assess(harmless).mass>=blind.mass ||
       hidden_reply::assess(seen).mass>=blind.mass) return 3;
    const auto quiet=hidden_reply::assess(from_fen("7k/8/8/8/8/8/8/K7 b - - 0 25"));
    if(quiet.mass!=0 || quiet.hidden!=0) return 4;
    // Already terminal: Black can take the White king. Never count a trap here.
    if(hidden_reply::assess(from_fen("7k/8/8/8/8/8/r7/K7 b - - 0 25")).legal) return 5;
    std::cout<<"{\"sameOpponentView\":true,\"recaptureProbability\":"<<take
             <<",\"hiddenWinningReplyMass\":"<<blind.mass<<",\"safeReplies\":"<<blind.safe
             <<",\"visibleControlMass\":"<<hidden_reply::assess(seen).mass<<"}\n";
}
