// The input uses distinct boards and stays alive until the spill has been seeded.
void seed_bulk(CompatibleSample& sample,const std::unordered_set<State,Hash>& unique){
    struct Ref { U priority; const State* board; };
    auto less=[](const Ref& a,const Ref& b){
        if(a.priority!=b.priority) return a.priority<b.priority;
        return RankedBoard{a.priority,*a.board}<RankedBoard{b.priority,*b.board};
    };
    std::vector<Ref> ranks;
    ranks.reserve(unique.size());
    for(const State& s:unique){
        U h=U(Hash{}(s))^sample.salt;
        h=(h^(h>>30))*0xbf58476d1ce4e5b9ULL;
        h=(h^(h>>27))*0x94d049bb133111ebULL;
        ranks.push_back({h^(h>>31),&s});
    }
    if(ranks.size()>sample.limit){
        auto first_unused=ranks.begin()+sample.limit;
        std::nth_element(ranks.begin(),first_unused,ranks.end(),less);
        ranks.resize(sample.limit);
    }
    std::sort(ranks.begin(),ranks.end(),less);
    for(auto r:ranks)
        sample.kept.emplace_hint(sample.kept.end(),RankedBoard{r.priority,*r.board});
}
