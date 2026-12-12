// Standalone private-input replay. Staging adds a swap-only overflow snapshot
// hook to the frozen enumerator and optionally reorders its pure predicates.
#include "belief.cpp"
#include <future>
#include <iostream>
#include <optional>
#include <numeric>
#include <random>
#include <deque>
using RNG = std::mt19937_64;
double now() {return std::chrono::duration<double>(Clock::now().time_since_epoch()).count();}
struct ClockLayer {using Boards=std::unordered_set<State,Hash>;};
struct ClockTracker {
    struct Op {bool move;std::string text;};
    size_t commits=0;
    std::deque<Op> queue;
};
#include "deep.hpp"

struct Anchor {
    std::vector<State> parents;
    bool started=false,pending=false;
    U salt=0,digest=0;
    std::string view;
};
U ordered_digest(const std::vector<State>& v,size_t count){
    U h=14695981039346656037ULL;
    for(size_t i=0;i<count;++i)h=(h^Hash{}(v.at(i)))*1099511628211ULL;
    return h;
}
size_t recover(const Pool& live,Anchor&& anchor,const ClockTracker& history){
    if(anchor.parents.empty())throw std::runtime_error("missing overflow source");
    const size_t width=live.overflow_sample;
    Pool replay(live.side,live.capacity);
    replay.started=anchor.started;replay.pending=anchor.pending;
    replay.overflow_seed=anchor.salt;replay.overflow_sample=2*width;
    replay.states.swap(anchor.parents);
    const auto parent_count=replay.states.size();
    double start=now();
    if(fb_observe(&replay,anchor.view.c_str(),0.) || replay.overflow_updates!=1 ||
       replay.states.size()!=2*width || ordered_digest(replay.states,width)!=anchor.digest)
        throw std::runtime_error("ranked primary checkpoint mismatch");
    const double regenerate=now()-start;
    start=now();
    struct Result {size_t visited;bool exhausted;std::vector<State> endpoints;};
    std::vector<std::future<Result>> jobs;
    for(size_t i=0;i<4;++i){
        jobs.emplace_back(std::async(std::launch::async,[&,i]{
            Pool shard(live.side,1);shard.started=true;
            shard.states.assign(replay.states.begin()+width+i*width/4,
                                replay.states.begin()+width+(i+1)*width/4);
            DeepFirst cursor(anchor.salt+i);
            auto found=cursor.find(shard,history,start+90,16);
            return Result{cursor.roots_seen,cursor.roots_seen==shard.states.size()&&cursor.path.empty(),std::move(found)};
        }));
    }
    std::unordered_set<State,Hash> endpoints;
    size_t visited=0;bool exhausted=true;
    for(auto& job:jobs){auto r=job.get();visited+=r.visited;exhausted &= r.exhausted;
        endpoints.insert(r.endpoints.begin(),r.endpoints.end());}
    std::cout<<"R "<<parent_count<<" "<<regenerate<<" "<<now()-start<<" "<<history.queue.size()
             <<" "<<visited<<" "<<exhausted<<" "<<endpoints.size()<<std::endl;
    return endpoints.size();
}
// A control with known support entirely reproducible from the retained parents.
void positive_control(){
    Pool frozen(false,8);frozen.overflow_sample=4;
    auto initial=frozen.states.front();
    if(fb_observe(&frozen,observation(initial,false).c_str(),0.))throw std::runtime_error(frozen.error);
    auto view=observation(apply(initial,parse_move("e2e4")),false);
    Anchor anchor;anchor.started=true;anchor.salt=0;anchor.view=view;anchor.parents=frozen.states;
    Pool oracle=frozen;oracle.overflow_sample=8;
    if(fb_observe(&oracle,view.c_str(),0.) || fb_observe(&frozen,view.c_str(),0.) ||
       oracle.states.size()!=8 || frozen.states.size()!=4)throw std::runtime_error("control did not overflow");
    anchor.digest=ordered_digest(frozen.states,4);
    auto after=apply(oracle.states[4],parse_move("d7d5"));
    ClockTracker history;
    history.queue.push_back({true,"d7d5"});
    history.queue.push_back({false,observation(after,false)});
    bool found=false;
    moves(after,after.turn,[&](Move m){
        auto next=apply(after,m);
        if(!found && survived(next,true)){
            history.queue.push_back({false,observation(next,false)});
            found=true;
        }
    });
    if(!found || !recover(frozen,std::move(anchor),history))throw std::runtime_error("lost known witness");
}
int main(int argc,char** argv){
    if(argc==2 && std::string(argv[1])=="control"){initialize();positive_control();return 0;}
    if(argc!=4)return 2;
    initialize();const bool recovery=std::string(argv[1])=="recover";
    Pool live(std::string(argv[2])=="white",4000000);live.overflow_sample=262144;
    live.overflow_seed=std::stoull(argv[3]);
    Anchor anchor;ClockTracker history;std::vector<std::string> views;
    std::string line;
    while(std::getline(std::cin,line)){
        if(line.rfind("move ",0)==0){
            auto own=line.substr(5);
            if(fb_move(&live,own.c_str()))throw std::runtime_error(live.error);
            if(!anchor.parents.empty())history.queue.push_back({true,own});
        }else if(line=="turn"||line=="last"){
            bool empty=false;uint64_t generated=0;
            const double start=now();
            for(const auto& view:views){
                if(!anchor.parents.empty())history.queue.push_back({false,view});
                if(empty)continue;
                const auto previous=live.overflow_updates;
                const auto started=live.started,pending=live.pending;
                // Only recording mode takes ownership of the displaced input vector.
                archive_target=recovery?&anchor.parents:nullptr;
                const int error=fb_observe(&live,view.c_str(),0.);
                archive_target=nullptr;generated+=live.generated;
                if(error){if(live.error!="empty")throw std::runtime_error(live.error);empty=true;}
                if(live.overflow_updates!=previous && recovery){
                    anchor.started=started;anchor.pending=pending;anchor.view=view;
                    anchor.salt=live.overflow_seed+previous*0x9e3779b97f4a7c15ULL;
                    anchor.digest=ordered_digest(live.states,live.states.size());
                    history.queue.clear();++history.commits;
                }
            }
            const double seconds=now()-start;
            std::cout<<"T "<<live.states.size()<<" "<<live.overflow_updates<<" "<<generated<<" "<<seconds
                     <<" "<<empty<<" "<<(line=="last"?ordered_digest(live.states,live.states.size()):0)<<std::endl;
            if(empty){if(line!="last")throw std::runtime_error("early contradiction");
                if(recovery)recover(live,std::move(anchor),history);}
            if(line=="last")return 0;
            views.clear();
        }else if(line.size()==64){views.push_back(line);}
        else throw std::runtime_error("bad private input");
    }
    return 2;
}
