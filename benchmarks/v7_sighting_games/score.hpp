// The prior and the menu are visible to the modeled defender in both calculations.
struct SightingRow {
    size_t candidate;
    std::string prior, menu, view;
    double mass;
    Vec replyValues;
};
struct SightingAdvice {
    size_t before=0, after=0;
    double delta=0.;
};
inline std::vector<size_t> sighting_best(const std::vector<SightingRow>& rows,
                                         const std::vector<size_t>& members) {
    Vec sum(rows[members.front()].replyValues.size(),0.);
    for(auto i:members) for(size_t b=0;b<sum.size();++b)
        sum[b]+=rows[i].mass*rows[i].replyValues.at(b);
    const auto best=*std::max_element(sum.begin(),sum.end());
    std::vector<size_t> winners;
    for(size_t b=0;b<sum.size();++b) if(sum[b]==best) winners.push_back(b);
    return winners;
}
inline std::vector<SightingAdvice> price_sightings(const std::vector<SightingRow>& rows) {
    std::vector<SightingAdvice> result(rows.size());
    std::map<std::pair<std::string,std::string>,std::vector<size_t>> groups;
    for(size_t i=0;i<rows.size();++i) groups[{rows[i].prior,rows[i].menu}].push_back(i);
    for(auto& entry:groups){
        const auto& members=entry.second;
        std::map<std::string,std::vector<size_t>> views;
        for(auto i:members) views[rows[i].view].push_back(i);
        if(views.size()<2) continue;
        const auto old=sighting_best(rows,members);
        for(auto& sub:views){
            const auto updated=sighting_best(rows,sub.second);
            for(auto i:sub.second){
                const auto& values=rows[i].replyValues;
                double a=0.,b=0.;
                for(auto j:old)a+=values[j]/old.size();
                for(auto j:updated)b+=values[j]/updated.size();
                result[i]={old.front(),updated.front(),b-a};
            }
        }
    }
    return result;
}
