// Read-only Black decision probe. Its sampler and evaluator are independent of v7.
namespace black_defense {
using namespace obscuro;

struct Trial {
    State board;
    bool danger;
    double weight;
};

std::vector<State> successors(const State& board, const std::vector<Move>& menu) {
    std::vector<State> children;
    for (auto m : menu) children.push_back(::apply(board,m));
    return children;
}

bool loses_king(const State& child) {
    U king = child.colors[false] & child.pieces[5];
    return !king || attacked(child,__builtin_ctzll(king),true);
}

struct ResponseGroup {
    std::vector<Move> menu;
    Vec scores;
    Vec safe_scores;
};

// One White reply for the same pair of White observations. White's earlier
// hidden history is unknown, so this is an explicit two-observation approximation.
std::pair<double,double> continuation(Move m, const std::vector<Trial>& trials,
                                     Evaluator& eval, double deadline) {
    std::map<std::string,ResponseGroup> groups;
    double value=0., safe_value=0., safe_mass=0.;
    for (const auto& t : trials) {
        if (!t.danger) safe_mass+=t.weight;
        auto b=::apply(t.board,m);
        if (auto end=terminal(b)) {
            value-=t.weight * *end;
            if (!t.danger) safe_value-=t.weight * *end;
            continue;
        }
        auto menu=actions(b);
        auto scores=eval.children(b,menu,successors(b,menu),deadline);
        auto key=observation(t.board,true)+observation(b,true);
        auto& group=groups[key];
        if (group.menu.empty()) {
            group.menu=menu;
            group.scores.resize(menu.size());
            group.safe_scores.resize(menu.size());
        }
        if (group.menu.size()!=menu.size()) throw std::runtime_error("White menu size mismatch");
        for (size_t i=0;i<menu.size();++i) {
            if (uci(group.menu[i])!=uci(menu[i])) throw std::runtime_error("White action mismatch");
            group.scores[i]+=t.weight*scores[i];
            if (!t.danger) group.safe_scores[i]+=t.weight*scores[i];
        }
    }
    for (const auto& entry : groups) {
        const auto& group=entry.second;
        size_t best=std::max_element(group.scores.begin(),group.scores.end())-group.scores.begin();
        value-=group.scores[best];
        safe_value-=group.safe_scores[best];
    }
    return {value,safe_value/safe_mass};
}

Metrics probe(const std::vector<State>& belief,const std::string& native,uint64_t seed,
              const std::string& engine,double seconds) {
    Metrics result;
    result.text("status","no mixed risk");
    if (belief.empty() || belief.front().turn) throw std::runtime_error("expected Black belief");
    RNG rng(seed);
    auto indices=sample_indices(belief.size(),std::min<size_t>(128,belief.size()),rng);
    auto menu=actions(belief[indices.front()]);
    auto it=std::find_if(menu.begin(),menu.end(),[&](Move m){return uci(m)==native;});
    if (it==menu.end()) throw std::runtime_error("native outside private menu");
    size_t n=it-menu.begin();
    std::vector<size_t> strata[2];
    for (auto i : indices) strata[loses_king(::apply(belief[i],*it))].push_back(i);
    result.set("panel",indices.size());
    result.set("risk",strata[1].size());
    if (strata[0].empty() || strata[1].empty()) return result;
    std::vector<size_t> risk(menu.size());
    for (auto i : indices) {
        auto other=actions(belief[i]);
        if (other.size()!=menu.size()) throw std::runtime_error("Black menu size mismatch");
        for (size_t j=0;j<menu.size();++j) {
            if (uci(other[j])!=uci(menu[j])) throw std::runtime_error("Black action mismatch");
            risk[j]+=loses_king(::apply(belief[i],menu[j]));
        }
    }
    Metrics cover;
    std::vector<size_t> choices;
    for (size_t j=0;j<menu.size();++j) {
        cover.set(uci(menu[j]),risk[j]);
        if (!risk[j]) choices.push_back(j);
    }
    result.fields["riskByMove"]=cover.json();
    if (choices.empty()) { result.text("status","no covering move"); return result; }
    std::vector<Trial> trials;
    for (int danger : {0,1}) {
        size_t take=std::min<size_t>(danger?4:8,strata[danger].size());
        double weight=double(strata[danger].size())/(indices.size()*take);
        for (size_t j=0;j<take;++j) trials.push_back({belief[strata[danger][j]],bool(danger),weight});
    }
    double deadline=now()+seconds;
    try {
        Evaluator eval(engine);
        Vec initial(menu.size());
        for (const auto& t : trials) if (!t.danger) {
            auto scores=eval.children(t.board,menu,successors(t.board,menu),deadline);
            for (size_t j=0;j<menu.size();++j) initial[j]-=t.weight*scores[j];
        }
        std::stable_sort(choices.begin(),choices.end(),[&](size_t a,size_t b){return initial[a]>initial[b];});
        choices.resize(std::min<size_t>(choices.size(),3));
        auto baseline=continuation(menu[n],trials,eval,deadline);
        result.set("nativeValue",baseline.first);
        result.set("nativeBenign",baseline.second);
        double best=baseline.first+0.02;
        std::string selected;
        Metrics tested;
        for (auto j : choices) {
            auto score=continuation(menu[j],trials,eval,deadline);
            Metrics m;m.set("value",score.first);m.set("benign",score.second);
            tested.fields[uci(menu[j])]=m.json();
            if (score.second>=baseline.second-0.15 && score.first>best) {
                best=score.first; selected=uci(menu[j]);
            }
        }
        check_time(deadline);
        result.fields["tested"]=tested.json();
        result.text("alternative",selected);
        result.text("status",selected.empty()?"keep native":"switch");
    } catch (const Deadline&) { result.text("status","incomplete"); }
    return result;
}
}
