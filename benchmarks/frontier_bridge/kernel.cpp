// Read-only, resumable importance proposals from an immutable exact frontier.
// This component is not imported by a playing bot.
#include "../endpoint_first/native.cpp"
#include <random>

namespace bridge {
using wb::Mass;
struct Part { size_t id; int kind; Mass mass, cumulative; };
struct Sampler {
    wb::Belief* b;
    std::vector<size_t> stamp;
    std::vector<Part> parts;
    size_t indexing=0, origin=0, origin_depth=0, scans=0, completed=0, draws=0;
    int phase=0; // 0=index, 1=choose prefix, 2=prepare, 3=scan, 4=publish
    Mass total=0, weight=0, accepted=0, denominator=1;
    size_t cursor=0;
    std::unique_ptr<wb::Node> task;
    Move chosen{};
    std::vector<std::string> actions;
    std::vector<Mass> factors;
    std::mt19937_64 rng;
    std::string result;
    explicit Sampler(wb::Belief* belief,uint64_t seed):b(belief),stamp(version()),rng(seed) {}
    std::vector<size_t> version() const {
        return {b->events.size(),b->services,b->transitions,b->compactions,b->retired,b->merges,b->live_nodes,b->nodes.size()};
    }
    void verify() const {
        if(stamp!=version() || b->failed)throw std::runtime_error("bridge frontier changed; stale endpoint refused");
    }
    Mass uniform() { ++draws; return std::generate_canonical<Mass,64>(rng); }
    void push(size_t id,int kind,Mass mass) {
        if(mass>0) {total+=mass;parts.push_back({id,kind,mass,total});}
    }
    void index_one() {
        if(indexing==b->nodes.size()) {phase=1;return;}
        const size_t id=indexing++;
        if(!b->nodes[id])return;
        const auto& n=*b->nodes[id];
        if(n.depth==b->events.size()) {push(id,0,n.incoming);return;}
        push(id,1,n.pending);
        if(n.active>0) {
            Mass suffix=0;for(size_t i=n.cursor;i<n.probabilities.size();++i)suffix+=n.probabilities[i];
            push(id,2,n.active*suffix);
        }
    }
    void choose() {
        if(!(total>0))throw std::runtime_error("bridge frontier has no remaining mass");
        const Mass target=uniform()*total;
        auto it=std::upper_bound(parts.begin(),parts.end(),target,[](Mass v,const Part& p){return v<p.cumulative;});
        if(it==parts.end())it=std::prev(parts.end());
        origin=it-parts.begin();const auto& n=*b->nodes[it->id];
        task=std::make_unique<wb::Node>(n);origin_depth=n.depth;
        weight=total;actions.clear();factors.clear();accepted=0;
        cursor=it->kind==2 ? n.cursor : 0;denominator=1;
        if(it->kind==2) {
            denominator=0;for(size_t i=cursor;i<n.probabilities.size();++i)denominator+=n.probabilities[i];
        }
        phase=it->kind==0 ? 4 : 2;
    }
    void prepare() {
        if(!task->prepared)b->prepare(*task); // Only the private task is mutated.
        accepted=0;phase=3;
    }
    std::pair<State,wb::Repetitions> successor(Move m) const {
        State child=::apply(task->board,m);auto reps=task->reps;
        if(child.halfmove==0 || child.rights!=task->board.rights)reps.clear();
        ++reps[wb::canonical(child,false)];
        return {child,std::move(reps)};
    }
    void scan_one() {
        if(cursor<task->menu.size()) {
            const size_t i=cursor++;const Move m=task->menu[i];++scans;
            auto [child,reps]=successor(m);const auto& ev=b->events[task->depth];
            const int visits=reps.at(wb::canonical(child,false));
            if(ev.evidence.matches(child) && (!ev.continued || (visits<3 && live(child)))) {
                const Mass p=task->probabilities[i];accepted+=p;
                // Weighted reservoir over every compatible move, not top-k.
                if(uniform()*accepted<p)chosen=m;
            }
            return;
        }
        const Mass factor=accepted/denominator;factors.push_back(factor);weight*=factor;
        if(accepted==0) {phase=4;return;}
        actions.push_back(uci(chosen));auto [child,reps]=successor(chosen);
        task=std::make_unique<wb::Node>(child,std::move(reps),task->depth+1);
        cursor=0;denominator=1;phase=task->depth==b->events.size()?4:2;
    }
    void publish() {
        std::ostringstream out;out<<std::setprecision(21);
        out<<"{\"trial\":"<<completed<<",\"origin\":"<<origin<<",\"originDepth\":"<<origin_depth
           <<",\"depth\":"<<task->depth<<",\"weight\":"<<weight<<",\"upper\":"<<total
           <<",\"fen\":"<<std::quoted(wb::canonical(task->board,true))<<",\"repetitions\":"<<std::quoted(wb::encode(task->reps))
           <<",\"actions\":[";
        for(size_t i=0;i<actions.size();++i){if(i)out<<',';out<<std::quoted(actions[i]);}
        out<<"],\"factors\":[";for(size_t i=0;i<factors.size();++i){if(i)out<<',';out<<factors[i];}
        out<<"]}";result=out.str();++completed;task.reset();phase=1;
    }
    size_t advance(double seconds,size_t work) {
        verify();if(!std::isfinite(seconds)||seconds<0)throw std::runtime_error("invalid bridge deadline");
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);size_t done=0;
        while(result.empty() && done<work && Clock::now()<end) {
            switch(phase){case 0:index_one();break;case 1:choose();break;case 2:prepare();break;case 3:scan_one();break;case 4:publish();break;}
            ++done;
        }
        return done;
    }
    std::string state() const {
        std::ostringstream out;out<<std::setprecision(21);
        out<<"{\"phase\":"<<phase<<",\"indexed\":"<<indexing<<",\"parts\":"<<parts.size()
           <<",\"total\":"<<total<<",\"completed\":"<<completed<<",\"randomDraws\":"<<draws
           <<",\"scans\":"<<scans<<",\"cursor\":"<<cursor<<",\"weight\":"<<weight
           <<",\"accepted\":"<<accepted<<",\"ready\":"<<(!result.empty()?"true":"false")
           <<",\"activeDepth\":"<<(task?long(task->depth):-1)<<"}";return out.str();
    }
    std::string partition() const {
        verify();if(phase==0)throw std::runtime_error("bridge partition indexing incomplete");
        std::ostringstream out;out<<std::setprecision(21)<<'[';
        for(size_t i=0;i<parts.size();++i) {
            if(i)out<<',';const auto& p=parts[i];const auto& n=*b->nodes[p.id];
            out<<"{\"kind\":"<<p.kind<<",\"mass\":"<<p.mass<<",\"depth\":"<<n.depth
               <<",\"fen\":"<<std::quoted(wb::canonical(n.board,true))<<",\"repetitions\":"<<std::quoted(wb::encode(n.reps))<<",\"remaining\":[";
            if(p.kind==2)for(size_t j=n.cursor;j<n.menu.size();++j){if(j!=n.cursor)out<<',';out<<std::quoted(uci(n.menu[j]));}
            out<<"]}";
        }
        out<<']';return out.str();
    }
};
}
extern "C" void* bs_create(void* p,unsigned long long seed) {
    try{return new bridge::Sampler(static_cast<wb::Belief*>(p),seed);}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void bs_free(void* p){delete static_cast<bridge::Sampler*>(p);}
extern "C" long long bs_advance(void* p,double seconds,size_t work) {
    try{return static_cast<bridge::Sampler*>(p)->advance(seconds,work);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* bs_state(void* p){wb::text=static_cast<bridge::Sampler*>(p)->state();return wb::text.c_str();}
extern "C" const char* bs_partition(void* p) {
    try{wb::text=static_cast<bridge::Sampler*>(p)->partition();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" const char* bs_take(void* p) {
    auto* s=static_cast<bridge::Sampler*>(p);
    try{s->verify();wb::text=std::move(s->result);s->result.clear();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
