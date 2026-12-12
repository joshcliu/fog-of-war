// Read only Black's completed search. Forecast White by its simulated private histories.
namespace exchange_plan {
using namespace obscuro;
struct Endpoint { State board; double mass; };
struct ViewGroup { std::vector<Endpoint> boards; double mass=0.; bool recaptured=false; };

template<class T> std::vector<std::pair<size_t,double>> panel(const std::vector<T>& items,
        const Vec& weights, size_t cap, RNG& rng) {
    Vec probabilities=normalized(weights);
    std::vector<std::pair<size_t,double>> out;
    if (items.size()<=cap) {
        for(size_t j=0;j<items.size();++j) out.emplace_back(j,probabilities[j]);
        return out;
    }
    // A single random offset across equal probability intervals preserves expected mass.
    double offset=std::generate_canonical<double,53>(rng);
    size_t j=0; double c=probabilities[0];
    for(size_t k=0;k<cap;++k){
        while(c<(k+offset)/cap && j+1<items.size()) c+=probabilities[++j];
        if(!out.empty() && out.back().first==j) out.back().second+=1./cap;
        else out.emplace_back(j,1./cap);
    }
    return out;
}

Metrics prepare(const Agent& bot, const std::string& name, uint64_t seed, const std::string& engine, double seconds) {
    Metrics out, entries, whiteMoves;
    out.fields["entries"]="{}";
    out.text("status","unavailable");
    const auto& s=*bot.search;
    if (!s.actual || s.me || s.actual->identity!=Identity{false,bot.history}) return out;
    const auto& menu=s.actual->actions;
    auto it=std::find_if(menu.begin(),menu.end(),[&](Move m){return uci(m)==name;});
    if(it==menu.end()) return out;
    size_t index=it-menu.begin();
    std::vector<NodePtr> roots;
    Vec mass;
    double end=now()+seconds;
    std::map<std::string,ViewGroup> views;
    std::map<std::string,double> forecast;
    double recapture=0., noReply=0., nativeWhite=0.;
    RNG rng(seed);
    try {
        for(const auto& g:s.groups) for(size_t i=0;i<g.roots.size();++i){
            check_time(end);
            auto n=g.roots[i].node;
            double w=g.chance.at(i)*g.reach;
            if(n->histories[false]!=bot.history || !(w>0.)) continue;
            if(!n->info || n->children.size()!=menu.size() || uci(n->info->actions.at(index))!=name) return out;
            roots.push_back(n->children[index]); mass.push_back(w);
        }
        if(roots.empty()) return out;
        for(auto [j,weight]:panel(roots,mass,32,rng)){
            check_time(end);
            const auto& white=roots[j];
            if(white->terminal){noReply+=weight;continue;}
            auto replies=actions(white->board);
            auto info=s.infos.find({true,white->histories[true]});
            bool modeled=info!=s.infos.end();
            if(modeled) nativeWhite+=weight;
            auto afterCapture=observation(white->board,false);
            for(size_t r=0;r<replies.size();++r){
                Move move=replies[r];
                if(modeled && uci(info->second->actions.at(r))!=uci(move)) throw std::runtime_error("White private menu mismatch");
                double prob=modeled ? .9*info->second->rm.strategy.at(r)+.1/replies.size() : 1./replies.size();
                double w=weight*prob;
                forecast[uci(move)]+=w;
                if(move.to==it->to) recapture+=w;
                State after=::apply(white->board,move);
                if(terminal(after) || (white->children.size()==replies.size() && white->children[r]->terminal)) continue;
                auto key=afterCapture+observation(after,false);
                auto& group=views[key];
                if(group.mass>0 && group.recaptured!=(move.to==it->to)) throw std::runtime_error("private recapture mismatch");
                group.mass+=w;
                group.boards.push_back({after,w});
                group.recaptured=move.to==it->to;
            }
        }
    } catch(const Deadline&) {out.text("status","forecast deadline"); return out;}
    out.set("representedRoots",roots.size());
    out.set("modeledWhiteMass",nativeWhite);
    out.set("noWhiteReplyMass",noReply);
    out.set("recaptureMass",recapture);
    out.set("possibleViews",views.size());
    for(auto& [m,w]:forecast) whiteMoves.set(m,w);
    out.fields["whiteMoves"]=whiteMoves.json();
    std::vector<std::string> keys;
    for(const auto& item:views) keys.push_back(item.first);
    std::stable_sort(keys.begin(),keys.end(),[&](const auto& a,const auto& b){return views.at(a).mass>views.at(b).mass;});
    if(!keys.empty()){
        auto other=std::find_if(keys.begin()+1,keys.end(),[&](const auto& k){return views.at(k).recaptured!=views.at(keys.front()).recaptured;});
        if(other!=keys.end())std::rotate(keys.begin()+1,other,other+1);
    }
    // Start UCI lazily so its startup and all pricing use the same hard deadline.
    Evaluator eval(engine,true); eval.zero=false;
    double completedMass=0.;
    try{
        for(const auto& key:keys){
            check_time(end);
            const auto& group=views.at(key);
            Vec weights;
            for(const auto& e:group.boards) weights.push_back(e.mass);
            auto moves=actions(group.boards.front().board);
            Vec sums(moves.size(),0.);
            for(auto [j,w]:panel(group.boards,weights,8,rng)){
                const State& b=group.boards[j].board;
                auto legal=actions(b);
                if(legal.size()!=moves.size())throw std::runtime_error("Black private menu length");
                std::vector<State> children;
                for(size_t i=0;i<moves.size();++i){
                    if(uci(moves[i])!=uci(legal[i]))throw std::runtime_error("Black private menu mismatch");
                    children.push_back(::apply(b,moves[i]));
                }
                auto v=eval.children(b,moves,children,end);
                for(size_t i=0;i<moves.size();++i) sums[i]-=w*v[i];
            }
            size_t best=std::max_element(sums.begin(),sums.end())-sums.begin();
            Metrics entry, scores;
            for(size_t i=0;i<moves.size();++i) scores.set(uci(moves[i]),sums[i]);
            entry.set("mass",group.mass); entry.flag("recaptured",group.recaptured);
            entry.text("move",uci(moves.at(best)));entry.fields["scores"]=scores.json();
            entries.fields[key]=entry.json();completedMass+=group.mass;
        }
    }catch(const Deadline&){out.flag("deadline",true);}
    out.set("completedMass",completedMass);out.set("stockfishCalls",eval.calls);
    out.fields["entries"]=entries.json();out.text("status","forecast complete");
    return out;
}
}
