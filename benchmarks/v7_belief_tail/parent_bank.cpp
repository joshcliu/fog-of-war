#include "belief.cpp"
#include <deque>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <optional>
#include <random>
#include <sys/resource.h>

using RNG=std::mt19937_64;
static double now(){ return std::chrono::duration<double>(Clock::now().time_since_epoch()).count(); }
#include "deep.hpp"
#include "reserve.hpp"
#include "private_anchor.hpp"

struct PackedStates {
    std::optional<PrivateAnchorLayout> layout;
    std::vector<PrivateAnchorEntry> entries;
    State operator[](size_t index) const { return layout->unpack(entries.at(index)); }
    size_t size() const { return entries.size(); }
    bool empty() const { return entries.empty(); }
};
struct ParentBank {
    bool started=false, pending=false, side=false;
    PackedStates states;
};
static ParentBank parents;
static std::vector<double> packTimes;
static size_t peakPayload=0;
static void captureParents(const Pool& p) {
    const double start=now();
    parents.started=p.started;
    parents.pending=p.pending;
    parents.side=p.side;
    parents.states.layout.emplace(p.states.at(0),p.side);
    auto& entries=parents.states.entries;
    // Free the previous anchor before allocating its replacement.
    decltype(parents.states.entries){}.swap(entries);
    entries.reserve(p.states.size());
    for(const State& s:p.states) entries.push_back(parents.states.layout->pack(s));
    peakPayload=std::max(peakPayload,sizeof(parents)+entries.capacity()*sizeof(PrivateAnchorEntry));
    packTimes.push_back(now()-start);
}

int main(int argc,char** argv) {
    try {
        if(argc!=5)throw std::runtime_error("mode side seed bank");
        initialize();
        const bool side=std::string(argv[2])=="white";
        const auto seed=std::stoull(argv[3]);
        const double bank=std::stod(argv[4]);
        packingEnabled=std::string(argv[1])=="allParents";
        Pool live(side,4000000);
        live.overflow_seed=seed;live.overflow_sample=live.spare_limit=262144;
        ReserveHistory ordinary(side,seed), history(side,seed);
        DeepFirst parentCursor(seed ^ 0xae832c97ULL);
        bool empty=false, tested=false;
        double turnStart=now(), priorTax=0, allowance=0, elapsed=0;
        size_t returned=0, generations=0, ordinaryReturned=0, anchorSize=0, atEmpty=0, decision=1;
        std::vector<size_t> follow;
        for(std::string line;std::getline(std::cin,line);) {
            if(line=="next"){
                if(!tested && empty)throw std::runtime_error("earlier exhaustion");
                ++decision;turnStart=now();priorTax=std::accumulate(packTimes.begin(),packTimes.end(),0.);
                continue;
            }
            if(line=="recover") {
                if(!empty||tested||ordinary.anchor.states.empty())throw std::runtime_error("archived exhaustion not reached");
                tested=true;atEmpty=decision;generations=ordinary.commits;anchorSize=parents.states.size();
                const double start=now();
                const double remaining=std::max(0.,bank-std::min(2.,bank*.25)-priorTax-(start-turnStart));
                allowance=std::max(0.,std::min({5.,remaining*.10,remaining-2.}));
                const double end=start+allowance;
                if(ordinary.restore(live,remaining)) {
                    ordinaryReturned=live.states.size();empty=false;
                } else if(packingEnabled && now()<end && !parents.states.empty()) {
                    auto found=parentCursor.find(parents,history,end,1);
                    if(!found.empty()){
                        auto more=parentCursor.find(parents,history,std::min(end,now()+.15),255);
                        std::unordered_set<State,Hash> seen(found.begin(),found.end());
                        for(const auto& s:more)if(seen.insert(s).second)found.push_back(s);
                        live.states=std::move(found);live.started=true;live.pending=false;live.error.clear();empty=false;
                    }
                }
                elapsed=now()-start;
                returned=empty?0:live.states.size();
                // Subsequent observations grade descendants of this recovery only.
                packingEnabled=false;
                continue;
            }
            if(line=="grade"){follow.push_back(empty?0:live.states.size());continue;}
            const bool acting=line.rfind("move ",0)==0;
            const std::string input=acting?line.substr(5):line;
            if(!tested) ordinary.record(acting,input);
            const auto before=live.overflow_updates;
            if(!empty) {
                const int rc=acting?fb_move(&live,input.c_str()):fb_observe(&live,input.c_str(),0.);
                if(rc){
                    if(live.error!="empty")throw std::runtime_error(live.error);
                    empty=true;live.states.clear();
                }
            }
            if(!tested && live.overflow_updates!=before) {
                ordinary.snapshot(live);history.queue.clear();++history.commits;
            }
            if(!tested && !parents.states.empty())history.queue.push_back({acting,input});
        }
        if(!tested)throw std::runtime_error("missing target");
        struct rusage usage{};
        if(getrusage(RUSAGE_SELF,&usage))return 2;
        std::cout<<std::setprecision(12)<<"{\"turn\":"<<atEmpty<<",\"overflows\":"<<generations
                 <<",\"ordinaryReturned\":"<<ordinaryReturned<<",\"returned\":"<<returned<<",\"parentCount\":"<<anchorSize
                 <<",\"parentsVisited\":"<<parentCursor.roots_seen<<",\"retainedBytes\":"<<peakPayload
                 <<",\"allowance\":"<<allowance<<",\"recoverySeconds\":"<<elapsed<<",\"rssKiB\":"<<usage.ru_maxrss
                 <<",\"packSeconds\":[";
        for(size_t i=0;i<packTimes.size();++i){if(i)std::cout<<',';std::cout<<packTimes[i];}
        std::cout<<"],\"follow\":[";
        for(size_t i=0;i<follow.size();++i){if(i)std::cout<<',';std::cout<<follow[i];}
        std::cout<<"]}"<<std::endl;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
