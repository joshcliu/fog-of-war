// Private-observation proposal queue. The live Pool remains owned by the exact updater.
#pragma once
#include <cmath>
#include <map>
#include <random>
namespace group_preview {
inline double clockNow() { return std::chrono::duration<double>(Clock::now().time_since_epoch()).count(); }
constexpr size_t maxSurvey=4096, maxPreview=512;
constexpr int buckets=768;
struct Family {
    U left, entered, lost;
    int code;
    bool operator<(const Family& b) const {return std::tie(left,entered,lost,code)<std::tie(b.left,b.entered,b.lost,b.code);}
};
inline int count(U x) {return __builtin_popcountll(x);}
inline Family explain(const State& s,const CompiledView& obs,U seenEnemy) {
    const bool us=obs.side;
    U enemy=s.colors[!us], old=enemy&obs.known, seen=obs.colors[!us];
    U left=old&~seen, entered=seen&~old, lost=s.colors[us]&~obs.ours;
    // The departure, arrival, and captured square separate observation explanations.
    // Coarser features pool training statistics for explanations on different squares.
    U king=s.pieces[5]&s.colors[us];
    int k=__builtin_ctzll(king);
    U lines=slides(k,s.occupied(),true,true);
    bool ray=bool(lines&enemy&(s.pieces[2]|s.pieces[3]|s.pieces[4]));
    bool near=bool((knights[k]|kings[k])&enemy);
    int code=std::min(2,count(left))+3*std::min(2,count(entered))+9*bool(lost);
    code=code*2+ray;code=code*2+near;code=code*2+bool(left&seenEnemy);
    code=code*2+bool(entered&seenEnemy);code=code*2+bool(enemy&s.pieces[4]&obs.known);
    return {left,entered,lost,code};
}
struct GroupInfo {double priority;bool danger;};
struct Entry {size_t index;double race;bool danger;};
struct Result {
    std::vector<State> boards;
    size_t families=0, scanned=0, expanded=0, accepted=0;
    double seconds=0,first=-1;
};
inline Result preview(const Pool& source,const CompiledView& obs,U previousEnemy,U seed,int mode,
                      const double* weights,double hardEnd) {
    Result r;const double start=clockNow();
    std::mt19937_64 rng(seed);
    const size_t n=std::min(maxSurvey,source.states.size());
    std::map<Family,GroupInfo> group;
    std::vector<Entry> entries;
    entries.reserve(n);
    for(size_t i=0;i<n;i++) {
        if((i%32)==0 && clockNow()>=hardEnd)break;
        const size_t lo=i*source.states.size()/n,hi=(i+1)*source.states.size()/n;
        size_t idx=std::uniform_int_distribution<size_t>(lo,hi-1)(rng);
        auto key=explain(source.states[idx],obs,previousEnemy);
        auto it=group.find(key);
        if(it==group.end()){
            const bool danger=((key.code/16)%2)||((key.code/8)%2);
            double evidence=1./(1.+std::max(0,count(key.left)-1)+std::max(0,count(key.entered)-1));
            double priority=mode==2?weights[key.code]:evidence;
            it=group.emplace(key,GroupInfo{priority,danger}).first;
        }
        double u=std::max(1e-14,std::generate_canonical<double,53>(rng));
        entries.push_back({idx,-std::log(u)/it->second.priority,it->second.danger});
    }
    r.scanned=entries.size();r.families=group.size();
    std::vector<size_t> ordinary(entries.size()), ordered, threat;
    std::iota(ordinary.begin(),ordinary.end(),0);
    std::shuffle(ordinary.begin(),ordinary.end(),rng);
    ordered=ordinary;
    if(mode) {
        std::sort(ordered.begin(),ordered.end(),[&](size_t a,size_t b){return entries[a].race<entries[b].race;});
        for(auto i:ordinary)if(entries[i].danger)threat.push_back(i);
    }
    CompatibleSample keep{maxPreview,seed,{}};
    size_t iu=0,io=0,it=0;
    std::vector<bool> used(entries.size());
    auto take=[&](const std::vector<size_t>& queue,size_t& cursor) {
        while(cursor<queue.size() && used[queue[cursor]])++cursor;
        return cursor==queue.size()?entries.size():queue[cursor++];
    };
    while(r.expanded<entries.size() && clockNow()<hardEnd) {
        auto pos=entries.size();
        if(mode && r.expanded%4==1)pos=take(threat,it);
        if(mode && r.expanded%4>=2)pos=take(ordered,io);
        if(pos==entries.size())pos=take(ordinary,iu);
        if(pos==entries.size())break;
        used[pos]=true;++r.expanded;
        const auto& s=source.states[entries[pos].index];
        moves(s,s.turn,[&](Move m){
            State c=apply(s,m);
            if(!obs.accepts(c,true,!obs.side))return;
            if(!r.accepted)r.first=clockNow()-start;
            ++r.accepted;keep.offer(c);
        });
    }
    for(const auto& entry:keep.kept)r.boards.push_back(entry.board);
    r.seconds=clockNow()-start;
    return r;
}
}
