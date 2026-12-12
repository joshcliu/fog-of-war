// A sealed post-search readout. Its inputs are our move and our own resulting view.
namespace reply_likelihood {
using namespace obscuro;
using Distribution = std::map<std::string,double>;

inline Metrics predict(const Agent& bot,const std::string& played,const std::string& after_own){
    const Search& search=*bot.search;
    if(search.actual->identity!=Identity{search.me,bot.history})
        throw std::runtime_error("Private history mismatch");
    const auto& moves=search.actual->actions;
    size_t a=0;
    while(a<moves.size() && uci(moves[a])!=played)++a;
    if(a==moves.size())throw std::runtime_error("Recorded move absent");
    std::array<Distribution,4> laws; // next view (stock,fixed), hidden move (stock,fixed)
    double mass=0.,expanded=0.,mixed=0.;
    size_t paths=0;
    for(const auto& group:search.groups)for(size_t i=0;i<group.roots.size();++i){
        const auto& root=group.roots[i].node;
        const double w=group.prior*group.chance.at(i);
        if(root->info!=search.actual || w<=0.)continue;
        const auto& reply=root->children.at(a);
        if(observation(reply->board,search.me)!=after_own)continue;
        mass+=w;++paths;
        if(reply->terminal){
            for(auto& dist:laws)dist["END"]+=w;
            continue;
        }
        auto menu=actions(reply->board);
        if(menu.empty())throw std::runtime_error("Empty nonterminal reply menu");
        const bool ready=!reply->children.empty();
        Vec ordinary(menu.size(),1./menu.size()),fixed=ordinary;
        if(ready){
            if(reply->children.size()!=menu.size() || !reply->info)throw std::runtime_error("Broken reply tree");
            ordinary=search.opponent_likelihood(reply,false);
            fixed=search.opponent_likelihood(reply,true);
            expanded+=w;
            size_t grown=0;
            for(const auto& child:reply->children)grown+=!child->children.empty();
            if(grown && grown<menu.size())mixed+=w;
        }
        for(size_t j=0;j<menu.size();++j){
            const std::string move=uci(menu[j]);
            if(ready && uci(reply->info->actions.at(j))!=move)throw std::runtime_error("Reply order mismatch");
            State board=ready?reply->children[j]->board : ::apply(reply->board,menu[j]);
            const std::string next=observation(board,search.me);
            laws[0][next]+=w*ordinary[j];laws[1][next]+=w*fixed[j];
            laws[2][move]+=w*ordinary[j];laws[3][move]+=w*fixed[j];
        }
    }
    Metrics result;result.set("paths",paths);result.set("coveredMass",mass);
    if(mass<=0.)return result;
    result.set("expandedShare",expanded/mass);result.set("mixedDepthShare",mixed/mass);
    const char* names[]={"stockView","fixedView","stockMove","fixedMove"};
    for(size_t i=0;i<laws.size();++i){
        Metrics row;double sum=0.;
        for(const auto& entry:laws[i]){row.set(entry.first,entry.second/mass);sum+=entry.second/mass;}
        if(std::abs(sum-1.)>1e-7)throw std::runtime_error("Unnormalized likelihood");
        result.fields[names[i]]=row.json();
    }
    return result;
}
}
