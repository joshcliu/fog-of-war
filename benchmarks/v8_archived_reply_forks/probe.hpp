// Called only on a disposable snapshot. All candidate inputs come from the focal search.
namespace archived_reply {
using namespace obscuro;

struct Row {
    int action;
    double mass;
    std::vector<std::string> moves;
    Vec values;
};

inline WeightedRoots panel(Search& search, RNG& rng) {
    WeightedRoots roots;
    double total=0.;
    for (auto& [node, weight]:search.weighted_roots(true)) {
        if (node->info!=search.actual || weight<=0.) continue;
        roots.emplace_back(node,weight);
        total+=weight;
    }
    if (roots.empty()) return roots;
    for (auto& root:roots) root.second/=total;
    constexpr int limit=24;
    if (roots.size()<=limit) return roots;
    WeightedRoots sampled;
    double offset=std::generate_canonical<double,53>(rng);
    size_t index=0;
    double cumulative=roots[0].second;
    for (int i=0;i<limit;++i) {
        double mark=(i+offset)/limit;
        while (index+1<roots.size() && mark>=cumulative) cumulative+=roots[++index].second;
        if (sampled.empty() || sampled.back().first!=roots[index].first)
            sampled.emplace_back(roots[index].first,0.);
        sampled.back().second+=1./limit;
    }
    return sampled;
}

inline Metrics run(Agent& actor,const std::string& original,uint64_t seed) {
    auto& search=*actor.search;
    auto info=search.actual;
    if (!info || info->identity!=Identity{search.me,actor.history})
        throw std::runtime_error("stale private decision");
    Metrics out;
    out.text("selected",original);
    out.flag("disagreement",false);
    if (info->actions.size()<2) return out;
    size_t first=0;
    while (first<info->actions.size() && uci(info->actions[first])!=original) ++first;
    if (first==info->actions.size()) throw std::runtime_error("archived action absent");
    size_t other=first==0?1:0;
    for (size_t i=0;i<info->actions.size();++i)
        if (i!=first && info->utilities[i]>info->utilities[other]) other=i;
    out.text("alternative",uci(info->actions[other]));
    RNG rng(seed);
    auto roots=panel(search,rng);
    std::unordered_set<State,Hash> boards;
    for (auto& r:roots) boards.insert(r.first->board);
    out.set("boards",boards.size());
    if (boards.size()<4) return out;
    std::map<std::string,std::vector<Row>> groups;
    Vec score(2),terminalMass(2);
    for (auto& [root,weight]:roots) {
        // Only the modeled defender's view immediately before and after the focal action.
        auto previous=observation(root->board,!search.me);
        for (int a=0;a<2;++a) {
            auto next=root->children.at(a==0?first:other);
            if (next->terminal) {
                terminalMass[a]+=weight;
                score[a]+=weight*next->value;
                continue;
            }
            auto menu=actions(next->board);
            if (menu.empty()) throw std::runtime_error("nonterminal empty menu");
            std::string key=previous+"|"+observation(next->board,!search.me)+"|";
            Row row{a,weight,{},{}};
            std::vector<State> successors;
            for (auto move:menu) {
                row.moves.push_back(uci(move));
                key+=row.moves.back()+",";
                successors.push_back(::apply(next->board,move));
            }
            row.values=search.evaluators.front()->children(next->board,menu,successors,infinity);
            for (size_t i=0;i<menu.size();++i) {
                auto leaf=search.leaf(successors[i],{},next->trail);
                row.values[i]=leaf->terminal?leaf->value:row.values[i]*(search.me?1.:-1.);
            }
            groups[key].push_back(std::move(row));
        }
    }
    std::array<std::map<std::string,double>,2> replies;
    double sharedMass=0.;
    for (const auto& [key,rows]:groups) {
        Vec sums(rows.front().moves.size());
        for (const auto& r:rows) {
            if (r.moves!=rows.front().moves) throw std::runtime_error("private menu mismatch");
            for (size_t i=0;i<sums.size();++i) sums[i]+=r.mass*r.values[i];
        }
        // Equal prior on the two focal actions. The defender minimizes focal value.
        auto best=std::min_element(sums.begin(),sums.end())-sums.begin();
        for (const auto& r:rows) {
            score[r.action]+=r.mass*r.values[best];
            replies[r.action][r.moves[best]]+=r.mass;
            if (rows.size()>1) sharedMass+=.5*r.mass;
        }
    }
    for (int a=0;a<2;++a) {
        double sum=terminalMass[a];
        Metrics mass;
        for (const auto& [move,w]:replies[a]) {sum+=w;mass.set(move,w);}
        if (std::abs(sum-1.)>1e-8) throw std::runtime_error("missing panel mass");
        out.fields[a?"alternativeReplies":"archivedReplies"]=mass.json();
    }
    auto count=std::count_if(replies[0].begin(),replies[0].end(),[](const auto& r){return r.second>=.20-1e-10;});
    out.flag("disagreement",count>=2);
    out.set("sharedMass",sharedMass);out.set("groups",groups.size());
    out.fields["estimatedValues"]=array_json(score);
    if (count>=2 && score[1]-score[0]>=.03) out.text("selected",uci(info->actions[other]));
    return out;
}
}
