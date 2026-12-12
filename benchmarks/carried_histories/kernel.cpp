// Carry completed importance trajectories through private evidence. The exact
// parent and its approximate sampled cloud remain separate measures.
#include "../persistent_bridge/kernel.cpp"

namespace carried {
using wb::Mass;
struct Particle {
    State board;
    wb::Repetitions reps;
    size_t depth, id;
    Mass log_weight;
};

struct Bank {
    wb::Belief* b;
    bridge::Sampler worker;
    std::vector<std::unique_ptr<Particle>> particles;
    std::vector<wb::Event> ledger;
    const int model;
    const bool side;
    const std::vector<double> odds, head;
    size_t capacity, live_count=0, trials=0, initial_zeros=0, rejected=0;
    size_t cursor=0, active=size_t(-1), completed=0, synchronizations=0;
    size_t origin_depth=0;
    std::string origin_fen, origin_reps, publication;
    Mass origin_log_weight=0;
    bool zero=false;
    explicit Bank(wb::Belief* parent,uint64_t seed,size_t cap):b(parent),
        worker(parent,seed),ledger(parent->events),model(parent->model),side(parent->side),
        odds(parent->odds),head(parent->head),capacity(cap) {}

    void identity() const {
        if(b->failed || b->model!=model || b->side!=side || b->odds!=odds || b->head!=head)
            throw std::runtime_error("carried bank model identity changed");
        if(b->events.size()<ledger.size())throw std::runtime_error("carried bank history shrank");
        for(size_t i=0;i<ledger.size();++i)
            if(!persistent_bridge::Sampler::same_event(ledger[i],b->events[i]))
                throw std::runtime_error("carried bank history prefix changed");
    }
    void sync() {
        identity();
        if(b->events.size()==ledger.size())return;
        while(ledger.size()<b->events.size())ledger.push_back(b->events[ledger.size()]);
        cursor=0;++synchronizations;
        // An unacknowledged result is evidence of its original endpoint only.
        // Refuse stale readout; its committed particle will be advanced again.
        publication.clear();
        if(active!=size_t(-1) && !zero && worker.phase==4 && worker.task->depth<ledger.size()) {
            worker.phase=2;worker.cursor=0;worker.denominator=1;worker.accepted=0;
        }
    }
    int add(const char* fen,const char* repetition,size_t depth,Mass log_weight,bool positive) {
        sync();
        if(depth!=ledger.size())throw std::runtime_error("carried bank accepts only current samples");
        if(!positive){++trials;++initial_zeros;return 1;}
        if(!std::isfinite(log_weight))throw std::runtime_error("carried bank invalid log weight");
        if(live_count>=capacity)return 0; // Caller retains its unaccepted sample.
        State board=from_fen(fen);auto reps=wb::decode(repetition);
        if(reps.empty())throw std::runtime_error("carried bank requires repetition context");
        if(!ledger.empty() && !ledger.back().evidence.matches(board))
            throw std::runtime_error("carried bank sample disagrees with current private view");
        auto p=std::make_unique<Particle>(Particle{board,std::move(reps),depth,trials,log_weight});
        particles.push_back(std::move(p));++trials;++live_count;return 1;
    }
    void begin(size_t i) {
        auto& p=*particles[i];active=i;zero=false;
        origin_depth=p.depth;origin_fen=wb::canonical(p.board,true);origin_reps=wb::encode(p.reps);
        origin_log_weight=p.log_weight;
        worker.task=std::make_unique<wb::Node>(p.board,p.reps,p.depth);
        worker.cursor=0;worker.denominator=1;worker.accepted=0;worker.weight=1;
        worker.actions.clear();worker.factors.clear();worker.phase=2;
    }
    void commit() {
        auto& p=*particles[active];auto& t=*worker.task;
        Mass logw=origin_log_weight;
        for(auto z:worker.factors)if(z>0)logw+=std::log(z);
        if(!zero && t.depth!=ledger.size())throw std::runtime_error("carried bank stale commit");
        std::ostringstream out;out<<std::setprecision(21)
            <<"{\"id\":"<<p.id<<",\"originDepth\":"<<origin_depth
            <<",\"originFen\":"<<std::quoted(origin_fen)<<",\"originRepetitions\":"<<std::quoted(origin_reps)
            <<",\"originLogWeight\":"<<origin_log_weight<<",\"targetDepth\":"<<ledger.size()
            <<",\"depth\":"<<t.depth<<",\"fen\":"<<std::quoted(wb::canonical(t.board,true))
            <<",\"repetitions\":"<<std::quoted(wb::encode(t.reps))<<",\"globalLogWeight\":";
        if(zero)out<<"null";else out<<logw;
        out<<",\"actions\":[";
        for(size_t i=0;i<worker.actions.size();++i){if(i)out<<',';out<<std::quoted(worker.actions[i]);}
        out<<"],\"factors\":[";
        for(size_t i=0;i<worker.factors.size();++i){if(i)out<<',';out<<worker.factors[i];}
        out<<"]}";publication=out.str();
        if(zero){particles[active].reset();--live_count;++rejected;}
        else {p.board=t.board;p.reps=t.reps;p.depth=t.depth;p.log_weight=logw;}
        active=size_t(-1);worker.task.reset();++completed;
    }
    size_t advance(double seconds,size_t work) {
        if(!std::isfinite(seconds)||seconds<0)throw std::runtime_error("invalid carried bank deadline");
        if(seconds==0 || work==0)return 0;
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);sync();size_t done=0;
        while(publication.empty() && done<work && Clock::now()<end) {
            if(active==size_t(-1)) {
                if(cursor==particles.size())break;
                const size_t i=cursor++;
                if(particles[i] && particles[i]->depth<ledger.size())begin(i);
            } else if(worker.phase==2)worker.prepare();
            else if(worker.phase==3) {
                const size_t count=worker.factors.size();worker.scan_one();
                if(worker.factors.size()!=count && worker.factors.back()==0)zero=true;
            } else if(worker.phase==4)commit();
            else throw std::runtime_error("invalid carried bank phase");
            ++done;
        }
        return done;
    }
    std::string take() {sync();auto result=std::move(publication);publication.clear();return result;}
    std::string state() const {
        size_t pending=0,current=0;
        for(const auto& p:particles)if(p){if(p->depth==b->events.size())++current;else ++pending;}
        std::ostringstream out;out<<"{\"trials\":"<<trials<<",\"initialZeros\":"<<initial_zeros
            <<",\"rejected\":"<<rejected<<",\"live\":"<<live_count<<",\"current\":"<<current
            <<",\"pending\":"<<pending<<",\"slots\":"<<particles.size()<<",\"capacity\":"<<capacity
            <<",\"cursor\":"<<cursor<<",\"active\":"<<(active==size_t(-1)?-1:long(active))
            <<",\"phase\":"<<(active==size_t(-1)?-1:worker.phase)<<",\"scanCursor\":"<<worker.cursor
            <<",\"completed\":"<<completed<<",\"randomDraws\":"<<worker.draws<<",\"scans\":"<<worker.scans
            <<",\"synchronizations\":"<<synchronizations<<",\"ready\":"<<(!publication.empty()?"true":"false")<<"}";
        return out.str();
    }
    std::string snapshot() {
        sync();std::ostringstream out;out<<std::setprecision(21)<<'[';bool first=true;
        for(const auto& p:particles)if(p) {
            if(!first)out<<',';first=false;
            out<<"{\"id\":"<<p->id<<",\"depth\":"<<p->depth<<",\"globalLogWeight\":"<<p->log_weight
                <<",\"fen\":"<<std::quoted(wb::canonical(p->board,true))
                <<",\"repetitions\":"<<std::quoted(wb::encode(p->reps))<<"}";
        }
        out<<']';return out.str();
    }
    void compact() {
        sync();if(active!=size_t(-1) || !publication.empty())throw std::runtime_error("carried bank compaction while work active");
        particles.erase(std::remove_if(particles.begin(),particles.end(),[](const auto& p){return !p;}),particles.end());cursor=0;
    }
};
}
extern "C" void* cb_create(void* p,unsigned long long seed,size_t capacity) {
    try{return new carried::Bank(static_cast<wb::Belief*>(p),seed,capacity);}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void cb_free(void* p){delete static_cast<carried::Bank*>(p);}
extern "C" int cb_add(void* p,const char* fen,const char* reps,size_t depth,double logw,int positive) {
    try{return static_cast<carried::Bank*>(p)->add(fen,reps,depth,logw,positive);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" long long cb_advance(void* p,double seconds,size_t work) {
    try{return static_cast<carried::Bank*>(p)->advance(seconds,work);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" int cb_grant(void* p,size_t capacity) {
    auto* bank=static_cast<carried::Bank*>(p);
    if(capacity<bank->capacity){wb::error="carried bank capacity cannot shrink";return -1;}
    bank->capacity=capacity;return 0;
}
extern "C" int cb_compact(void* p) {
    try{static_cast<carried::Bank*>(p)->compact();return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* cb_state(void* p){wb::text=static_cast<carried::Bank*>(p)->state();return wb::text.c_str();}
extern "C" const char* cb_snapshot(void* p) {
    try{wb::text=static_cast<carried::Bank*>(p)->snapshot();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" const char* cb_take(void* p) {
    try{wb::text=static_cast<carried::Bank*>(p)->take();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
