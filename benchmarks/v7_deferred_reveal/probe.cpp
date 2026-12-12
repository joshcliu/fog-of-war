#include "belief.cpp"
#include "search.hpp"
#include "deferred.hpp"

using namespace obscuro;
struct LazyPool { const Children& states; };

static void check(int rc,const Pool& p) { if(rc) throw std::runtime_error(p.error); }
static void step(Pool& pool,const std::string& ev) {
    if(ev.rfind("move ",0)==0) check(fb_move(&pool,ev.c_str()+5), pool);
    else check(engineObserve<true,true>(&pool,ev.c_str(),0), pool);
}
static std::string modelEvent(const std::string& ev) {return ev.size()==64?ev:ev.substr(5);}
static Hist add(Recall& r,Hist h,const std::string& ev){
    return r.append(h,(ev.size()==64?"o:":"a:")+modelEvent(ev));
}
static void dumpRoots(Search& search) {
    if (search.sample_expired) throw std::runtime_error("learned sampler timed out");
    std::cout<<"ROOTS "<<search.roots.size()<<" "<<search.carried<<" "<<search.fresh_roots
             <<" "<<search.sample_candidates<<" "<<search.sample_swaps<<'\n';
    for(const auto& g:search.groups) for(size_t i=0;i<g.roots.size();++i){
        const auto& r=g.roots[i];
        std::cout<<to_fen(r.node->board)<<' '<<r.node->histories[0]<<' '<<r.node->histories[1]
                 <<' '<<r.fresh<<' '<<r.sampling_mass<<' '<<r.counter_reach<<' '<<r.opponent_reach
                 <<' '<<r.gift<<' '<<g.prior<<' '<<g.chance[i]<<' '<<g.reach<<'\n';
    }
}
template<class Range> static void verify(const Range& r,const Pool& reference) {
    if(r.size()!=reference.states.size())throw std::runtime_error("pool size mismatch");
    for(size_t i=0;i<r.size();++i) if(!(r[i]==reference.states[i]))
        throw std::runtime_error("ordered state mismatch at "+std::to_string(i));
}
int main(int argc,char** argv) {
 try {
    if(argc!=6) throw std::runtime_error("mode side seed quietCount revealCount");
    initialize(); std::cout<<std::hexfloat;
    bool audit=std::string(argv[1])=="audit", lazy=audit||std::string(argv[1])=="lazy";
    bool side=std::string(argv[2])=="white";
    uint64_t seed=std::stoull(argv[3]);
    std::vector<std::string> events;
    for(std::string s;std::getline(std::cin,s);)events.push_back(s);
    const size_t q=events.size()-4;
    if(events.size()<7||events[q-1]!=events[q]||events[q+2]==events[q+3]||
       events[q+1].rfind("move ",0)!=0) throw std::runtime_error("invalid quiet/reveal window");
    Pool pool(side,4000000); pool.overflow_seed=seed; pool.overflow_sample=pool.spare_limit=262144;
    Recall recall; Hist history=0;
    RNG rng(seed); PlacementClient client(side);
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    evaluators.emplace_back(std::make_unique<Evaluator>(std::getenv("FOW_STOCKFISH")));
    Search search(side,recall,evaluators,rng,32);
    search.sampler_client=&client; search.tactical_enabled=true; search.paper_v2=true;
    for(size_t i=0;i<q;++i){
        step(pool,events[i]); history=add(recall,history,events[i]);client.events.push_back(modelEvent(events[i]));
    }
    if(pool.overflow_updates)throw std::runtime_error("inexact prefix");
    std::optional<Pool> ref;
    if(audit)ref=pool;
    Children hidden{pool.states,{},{}}, after{pool.states,{},{}};
    history=add(recall,history,events[q]); client.events.push_back(events[q]);
    double t=now();
    if(lazy){if(!deferHidden(pool,events[q-1],events[q],hidden))throw std::runtime_error("ineligible quiet window");}
    else step(pool,events[q]);
    double quiet=now()-t;
    size_t quietCount=lazy?hidden.size():pool.states.size();
    if(quietCount!=std::stoull(argv[4]))throw std::runtime_error("archive quiet count");
    if(audit){step(*ref,events[q]);verify(hidden,*ref);}
    t=now();
    if(lazy)search.construct(LazyPool{hidden},history);else search.construct(pool,history);
    double firstSearch=now()-t,sampler1=search.sample_seconds;
    dumpRoots(search);
    Move own=parse_move(events[q+1].substr(5));
    // Both engines carry a real, reproducible tree. Give the recorded own action
    // four fully expanded reply menus before either arm sees the next view.
    t=now();
    for(size_t i=0;i<std::min(size_t(4),search.roots.size());++i){
        auto node=search.roots[i].node;
        for(size_t j=0;j<node->children.size();++j)
            if(uci(node->info->actions[j])==uci(own))search.expand(node->children[j],*evaluators[0]);
    }
    search.iteration();
    double refine=now()-t;
    for(size_t i=q+1;i<events.size();++i){
        history=add(recall,history,events[i]);client.events.push_back(modelEvent(events[i]));
    }
    t=now();
    if(lazy)recordKnown(hidden,own,after);else step(pool,events[q+1]);
    double known=now()-t;
    if(audit){step(*ref,events[q+1]);verify(after,*ref);}
    t=now();
    if(lazy){
        std::vector<ChildRef>().swap(hidden.ordered);
        resolveOwnView(after,events[q+2],pool);
        std::vector<ChildRef>().swap(after.ordered);
    }else step(pool,events[q+2]);
    double postOwn=now()-t;
    if(audit){step(*ref,events[q+2]);verify(pool.states,*ref);}
    t=now();step(pool,events[q+3]);double reveal=now()-t;
    if(pool.overflow_updates || pool.states.size()!=std::stoull(argv[5]))throw std::runtime_error("archive reveal count");
    if(audit){step(*ref,events[q+3]);verify(pool.states,*ref);}
    t=now();search.construct(pool,history);double lastSearch=now()-t;
    dumpRoots(search);
    std::cout<<std::defaultfloat<<std::setprecision(12)<<"TIME "<<quiet<<' '<<known<<' '<<postOwn<<' '<<reveal
             <<' '<<firstSearch<<' '<<refine<<' '<<lastSearch<<' '<<sampler1<<' '<<search.sample_seconds<<'\n';
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
