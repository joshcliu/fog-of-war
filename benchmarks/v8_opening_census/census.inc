// Exhaust each retained compatible board once, preserving distinct carried histories.
size_t census_target=0, census_covered=0;
bool census_memory_stop=false;
double paired_opening_seconds=4.;

bool memory_pressure() const {
#ifdef __linux__
    struct rlimit limit;
    if(getrlimit(RLIMIT_AS,&limit)!=0) throw std::runtime_error("cannot read memory limit");
    if(limit.rlim_cur!=RLIM_INFINITY){
        size_t pages=0;
        std::ifstream stat("/proc/self/statm");
        if(!(stat>>pages)) throw std::runtime_error("cannot read worker memory");
        const auto bytes=pages*static_cast<uint64_t>(sysconf(_SC_PAGESIZE));
        return bytes>=limit.rlim_cur-limit.rlim_cur/4;
    }
#endif
    return false;
}

void add_compatible_roots(const Pool& belief,Hist history,const std::unordered_set<State,Hash>& represented) {
    std::vector<size_t> missing;
    for(size_t i=0;i<belief.states.size();++i){
        if((i & 1023)==0)check_time(hard_deadline);
        if(!represented.count(belief.states[i]))missing.push_back(i);
    }
    census_covered=belief.states.size()-missing.size();
    requested_roots=missing.size();
    std::shuffle(missing.begin(),missing.end(),rng);
    for(auto index:missing){
        check_time(hard_deadline);
        if(census_covered && (fresh_roots%32)==0 && memory_pressure()){
            census_memory_stop=true;
            break;
        }
        const auto& board=belief.states[index];
        std::array<Hist,2> histories{};
        histories[me]=history;
        histories[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));
        Root root(leaf(board,histories));
        root.fresh=true;
        root.sampling_mass=1.;
        expand(root.node,*evaluators.front());
        roots.push_back(std::move(root));
        ++fresh_roots;
        ++census_covered;
    }
}
void census_metrics(Metrics& metrics)const {
    metrics.set("censusTarget",census_target);
    metrics.set("censusCovered",census_covered);
    metrics.flag("censusComplete",census_target && census_covered==census_target);
    metrics.flag("censusMemoryStop",census_memory_stop);
}
