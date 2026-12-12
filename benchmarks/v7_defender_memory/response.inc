// Every member with the same remembered sights, current view and legal menu must
// choose the same reply. All values are the immutable first evaluation.
struct Defense {
    size_t best=0, alternative=0;
};
inline std::vector<Defense> defender_replies(const std::vector<SightingRow>& rows) {
    using Key=std::tuple<std::string,std::string,std::string>;
    std::map<Key,std::vector<size_t>> groups;
    for (size_t i=0;i<rows.size();++i) groups[{rows[i].prior,rows[i].menu,rows[i].view}].push_back(i);
    std::vector<Defense> result(rows.size());
    for (const auto& [key,group] : groups) {
        Vec expected(rows[group.front()].replyValues.size(),0.);
        double mass=0.;
        for (size_t i : group) {
            mass+=rows[i].mass;
            for (size_t b=0;b<expected.size();++b) expected[b]+=rows[i].mass*rows[i].replyValues.at(b);
        }
        const size_t best=std::max_element(expected.begin(),expected.end())-expected.begin();
        size_t alt=best;
        for (size_t b=0;b<expected.size();++b) {
            if (b!=best && expected[b]+.06*mass>=expected[best] && (alt==best || expected[b]>expected[alt])) alt=b;
        }
        for (size_t i : group) result[i]={best,alt};
    }
    return result;
}
