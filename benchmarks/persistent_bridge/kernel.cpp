// Preserve copied completion tasks while the exact parent advances or normalizes.
#include "../frontier_bridge/kernel.cpp"

namespace persistent_bridge {
using wb::Mass;
struct Sampler: bridge::Sampler {
    std::vector<wb::Event> ledger;
    const int frozen_model;
    const bool frozen_side;
    const std::vector<double> frozen_odds, frozen_head;
    bool dirty=false, rejected_path=false;
    size_t rebuilds=0, extensions=0, revoked=0, synchronizations=0, source_endpoint=0, published_endpoint=0;
    Mass source_log_evidence=0, source_upper=0, global_log_weight=0;
    std::string source;
    explicit Sampler(wb::Belief* p,uint64_t seed):bridge::Sampler(p,seed),ledger(p->events),
        frozen_model(p->model),frozen_side(p->side),frozen_odds(p->odds),frozen_head(p->head) {}
    static bool same_event(const wb::Event& a,const wb::Event& c) {
        const auto& x=a.evidence;const auto& y=c.evidence;
        return a.own==c.own && a.continued==c.continued && x.side==y.side
            && x.known==y.known && x.occupied==y.occupied && x.ours==y.ours
            && x.pieces==y.pieces && x.colors==y.colors;
    }
    void identity() const {
        if(b->failed || b->model!=frozen_model || b->side!=frozen_side
           || b->odds!=frozen_odds || b->head!=frozen_head)
            throw std::runtime_error("persistent bridge model identity changed");
        if(b->events.size()<ledger.size())throw std::runtime_error("persistent bridge history shrank");
        for(size_t i=0;i<ledger.size();++i)if(!same_event(ledger[i],b->events[i]))
            throw std::runtime_error("persistent bridge history prefix changed");
    }
    void reset_index() {
        parts.clear();indexing=0;total=0;phase=0;dirty=false;++rebuilds;
    }
    void sync() {
        identity();const auto v=version();if(v==stamp)return;
        ++synchronizations;dirty=true;
        while(ledger.size()<b->events.size())ledger.push_back(b->events[ledger.size()]);
        stamp=v;
        if(task && !rejected_path && task->depth<b->events.size() && (phase==4 || phase==5)) {
            if(!result.empty()){result.clear();++revoked;}
            cursor=0;denominator=1;accepted=0;phase=2;++extensions;
        } else if(task && rejected_path && phase==5 && published_endpoint!=b->events.size()) {
            result.clear();phase=4;++revoked;
        }
        if(!task && result.empty())reset_index();
    }
    void choose_persistent() {
        bridge::Sampler::choose();const auto& p=parts[origin];const auto& n=*b->nodes[p.id];
        source_log_evidence=b->log_evidence;source_upper=total;source_endpoint=b->events.size();
        global_log_weight=source_log_evidence+std::log(source_upper);rejected_path=false;
        std::ostringstream out;out<<std::setprecision(21)<<"{\"kind\":"<<p.kind<<",\"mass\":"<<p.mass
            <<",\"depth\":"<<n.depth<<",\"fen\":"<<std::quoted(wb::canonical(n.board,true))
            <<",\"repetitions\":"<<std::quoted(wb::encode(n.reps))<<",\"remaining\":[";
        if(p.kind==2)for(size_t i=n.cursor;i<n.menu.size();++i){if(i!=n.cursor)out<<',';out<<std::quoted(uci(n.menu[i]));}
        out<<"]}";source=out.str();
    }
    void scan_persistent() {
        const size_t before=factors.size();bridge::Sampler::scan_one();
        if(factors.size()!=before) {
            const Mass z=factors.back();
            if(z==0)rejected_path=true;else global_log_weight+=std::log(z);
        }
    }
    void publish_persistent() {
        if(!rejected_path && task->depth!=b->events.size())throw std::runtime_error("persistent bridge stale publication");
        published_endpoint=b->events.size();
        std::ostringstream out;out<<std::setprecision(21);
        out<<"{\"trial\":"<<completed<<",\"origin\":"<<origin<<",\"originDepth\":"<<origin_depth
           <<",\"depth\":"<<task->depth<<",\"targetDepth\":"<<published_endpoint
           <<",\"weight\":"<<weight<<",\"upper\":"<<source_upper
           <<",\"sourceLogEvidence\":"<<source_log_evidence<<",\"sourceEndpoint\":"<<source_endpoint
           <<",\"globalLogWeight\":";
        if(rejected_path)out<<"null";else out<<global_log_weight;
        out<<",\"source\":"<<source<<",\"fen\":"<<std::quoted(wb::canonical(task->board,true))
           <<",\"repetitions\":"<<std::quoted(wb::encode(task->reps))<<",\"actions\":[";
        for(size_t i=0;i<actions.size();++i){if(i)out<<',';out<<std::quoted(actions[i]);}
        out<<"],\"factors\":[";for(size_t i=0;i<factors.size();++i){if(i)out<<',';out<<factors[i];}
        out<<"]}";result=out.str();phase=5; // Keep the copied task until acknowledgement.
    }
    size_t advance_persistent(double seconds,size_t work) {
        if(!std::isfinite(seconds)||seconds<0)throw std::runtime_error("invalid persistent deadline");
        // Zero-time service is inert, even when the parent has advanced.
        if(seconds==0 || work==0)return 0;
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);sync();size_t done=0;
        while(result.empty() && done<work && Clock::now()<end) {
            switch(phase){case 0:index_one();break;case 1:choose_persistent();break;case 2:prepare();break;
                case 3:scan_persistent();break;case 4:publish_persistent();break;default:throw std::runtime_error("invalid persistent phase");}
            ++done;
        }
        return done;
    }
    std::string take_persistent() {
        sync();if(result.empty())return "";
        if(published_endpoint!=b->events.size())throw std::runtime_error("persistent bridge stale readout");
        auto out=std::move(result);result.clear();task.reset();++completed;
        if(dirty)reset_index();else phase=1;
        return out;
    }
    std::string state_persistent() const {
        auto base=state();base.pop_back();std::ostringstream out;out<<std::setprecision(21)<<base
            <<",\"dirtyIndex\":"<<(dirty?"true":"false")<<",\"indexRebuilds\":"<<rebuilds
            <<",\"extensions\":"<<extensions<<",\"revokedPublications\":"<<revoked
            <<",\"synchronizations\":"<<synchronizations<<",\"sourceEndpoint\":"<<source_endpoint
            <<",\"sourceLogEvidence\":"<<source_log_evidence<<",\"sourceUpper\":"<<source_upper<<"}";
        return out.str();
    }
    std::string partition_persistent() const {
        identity();if(dirty || version()!=stamp)throw std::runtime_error("persistent bridge index is stale");
        return partition();
    }
};
}
extern "C" void* ps_create(void* p,unsigned long long seed) {
    try{return new persistent_bridge::Sampler(static_cast<wb::Belief*>(p),seed);}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void ps_free(void* p){delete static_cast<persistent_bridge::Sampler*>(p);}
extern "C" long long ps_advance(void* p,double seconds,size_t work) {
    try{return static_cast<persistent_bridge::Sampler*>(p)->advance_persistent(seconds,work);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* ps_state(void* p){wb::text=static_cast<persistent_bridge::Sampler*>(p)->state_persistent();return wb::text.c_str();}
extern "C" const char* ps_partition(void* p) {
    try{wb::text=static_cast<persistent_bridge::Sampler*>(p)->partition_persistent();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" const char* ps_take(void* p) {
    try{wb::text=static_cast<persistent_bridge::Sampler*>(p)->take_persistent();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
