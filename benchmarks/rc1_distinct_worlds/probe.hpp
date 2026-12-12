#pragma once
namespace obscuro {
struct SampleMeasured {};

// No live player uses this helper. The extra sample and exhaustive labels belong
// to the terminal diagnostic, after the original solver drew its reference roots.
inline Metrics distinct_forecast(const Pool& pool, const std::unordered_set<State,Hash>& carried,
                                const std::vector<SampledState>& picked, size_t histories,
                                size_t width, RNG random) {
    std::unordered_set<State,Hash> existing=carried, enlarged;
    for(const auto& p:picked){
        if(!existing.insert(pool.states[p.index]).second)throw std::runtime_error("duplicate fresh board");
    }
    enlarged=existing;
    const size_t goal=std::min(pool.states.size(),width);
    if(enlarged.size()<goal){
        auto more=sample_indices(pool.states.size(),goal-enlarged.size(),random,
                                 [&](size_t i){return !existing.count(pool.states[i]);});
        for(size_t i:more)enlarged.insert(pool.states[i]);
    }
    if(enlarged.size()!=std::max(goal,existing.size()))throw std::runtime_error("unfilled sample");
    const auto menu=actions(pool.states.at(0));
    std::vector<std::array<size_t,3>> exposed(menu.size());
    size_t old_count=0,new_count=0;
    for(const auto& s:pool.states){
        const bool old=existing.count(s),extended=enlarged.count(s);
        old_count+=old;new_count+=extended;
        for(size_t a=0;a<menu.size();++a){
            const State after=::apply(s,menu[a]);
            if(!(after.pieces[5]&after.colors[!pool.side]) || survived(after,pool.side))continue;
            ++exposed[a][0];exposed[a][1]+=old;exposed[a][2]+=extended;
        }
    }
    if(!old_count || old_count!=existing.size() || new_count!=enlarged.size())
        throw std::runtime_error("carried root outside exact belief");
    Metrics m,risk;
    m.set("positions",pool.states.size());m.set("carriedHistories",histories);
    m.set("carriedBoards",carried.size());m.set("fresh",picked.size());
    m.set("oldBoards",old_count);m.set("extendedBoards",new_count);
    for(size_t a=0;a<menu.size();++a){
        const auto& x=exposed[a];
        risk.fields[uci(menu[a])]=array_json({double(x[0])/pool.states.size(),double(x[1])/old_count,double(x[2])/new_count});
    }
    m.fields["risks"]=risk.json();
    return m;
}
}
