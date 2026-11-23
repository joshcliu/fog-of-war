void clock_census(const std::unordered_set<State,Hash>& exact) {
    struct Entry {size_t hash; const State* s;};
    auto key=[](const State& s){return std::tie(s.pieces,s.colors,s.promoted,s.rights,s.ep,s.turn,s.fullmove);};
    std::vector<Entry> rows;
    rows.reserve(exact.size());
    for(const State& s:exact){
        State neutral=s;neutral.halfmove=0;
        rows.push_back({Hash{}(neutral),&s});
    }
    std::sort(rows.begin(),rows.end(),[&](Entry a,Entry b){
        if(a.hash!=b.hash) return a.hash<b.hash;
        if(key(*a.s)!=key(*b.s)) return key(*a.s)<key(*b.s);
        return a.s->halfmove<b.s->halfmove;
    });
    std::array<size_t,101> histogram{};
    size_t groups=0,total=0;
    for(size_t i=0;i<rows.size();){
        size_t j=i+1;
        while(j<rows.size() && rows[i].hash==rows[j].hash && key(*rows[i].s)==key(*rows[j].s)){
            if(rows[j].s->halfmove<=rows[j-1].s->halfmove) throw std::runtime_error("duplicate clock");
            ++j;
        }
        if(j-i>100) throw std::runtime_error("invalid count of live draw clocks");
        ++groups; ++histogram[j-i]; total+=j-i;i=j;
    }
    if(total!=exact.size()) throw std::runtime_error("incomplete census");
    std::cout<<groups<<" "<<total;
    for(size_t i=1;i<histogram.size();++i) if(histogram[i]) std::cout<<" "<<i<<" "<<histogram[i];
    std::cout<<std::endl;
}
