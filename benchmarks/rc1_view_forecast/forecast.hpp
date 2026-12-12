// A forecast from a completed private tree, conditional on one committed legal action.
#pragma once
namespace obscuro {
inline std::string forecast_json(const Search& search,const Pool& belief,Move action) {
    if(!search.actual || std::none_of(search.actual->actions.begin(),search.actual->actions.end(),
        [&](Move m){return uci(m)==uci(action);})) throw std::runtime_error("queried action outside private menu");
    Vec reach,prior;
    std::vector<std::string> views;
    for(const auto& g:search.groups) for(size_t i=0;i<g.roots.size();++i) {
        const auto& root=g.roots[i].node;
        if(root->info!=search.actual) continue;
        views.push_back(observation(::apply(root->board,action),search.me));
        reach.push_back(g.reach*g.chance[i]);prior.push_back(g.prior*g.chance[i]);
    }
    if(views.empty() || belief.states.empty()) throw std::runtime_error("empty forecast");
    reach=normalized(reach);prior=normalized(prior);
    std::map<std::string,std::array<double,4>> probabilities;
    for(size_t i=0;i<views.size();++i) {
        auto& p=probabilities[views[i]];
        p[0]+=reach[i];p[1]+=prior[i];p[2]+=1./views.size();
    }
    for(const auto& state:belief.states) {
        const auto view=observation(::apply(state,action),search.me);
        probabilities[view][3]+=1./belief.states.size();
    }
    std::ostringstream out;out<<std::setprecision(17)<<"{";bool first=true;
    for(const auto& entry:probabilities) {
        if(!first)out<<',';first=false;
        out<<quote(entry.first)<<":[";
        for(size_t i=0;i<4;++i) {if(i)out<<',';out<<entry.second[i];}
        out<<']';
    }
    out<<'}';return out.str();
}
}
