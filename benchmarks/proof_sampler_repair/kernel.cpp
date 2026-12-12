// Experimental proof-sharing proposal. Frozen parent and playing bots untouched.
#include "../persistent_bridge/kernel.cpp"

namespace proof_sampler {
using wb::Mass;
struct Proof {
    size_t id, depth, required;
    std::string fen, repetitions;
    std::vector<std::pair<std::string,size_t>> children;
};
struct Sampler: persistent_bridge::Sampler {
    bool enabled, full_menu=true;
    size_t byte_limit, bytes=0, refused=0, hits=0, removed=0;
    size_t tree_generation=size_t(-1), tree_size=0, tree_cursor=0, source_generation=0;
    Mass source_base_upper=0;
    std::vector<Mass> tree;
    std::vector<Proof> proofs;
    std::unordered_map<std::string,size_t> certificates;
    std::vector<std::string> steps, removals;
    std::vector<std::pair<std::string,size_t>> excluded;
    std::string active_key;
    size_t remove_after_ack=size_t(-1), remove_proof=size_t(-1);
    explicit Sampler(wb::Belief* p,uint64_t seed,bool on,size_t limit):
        persistent_bridge::Sampler(p,seed),enabled(on),byte_limit(limit) {}

    static std::string key(const State& board,const wb::Repetitions& reps,size_t depth) {
        return std::to_string(depth)+"\n"+wb::canonical(board,true)+"\n"+wb::encode(reps);
    }
    size_t find(const std::string& k) const {
        const auto it=certificates.find(k);
        if(it==certificates.end() || proofs[it->second].required>b->events.size())return size_t(-1);
        return it->second;
    }
    void step_record(size_t depth,size_t early=size_t(-1)) {
        std::ostringstream out;out<<"{\"depth\":"<<depth<<",\"early\":";
        if(early==size_t(-1))out<<"null";else out<<early;
        out<<",\"excluded\":[";
        for(size_t i=0;i<excluded.size();++i){if(i)out<<',';out<<'['<<std::quoted(excluded[i].first)<<','<<excluded[i].second<<']';}
        out<<"]}";steps.push_back(out.str());excluded.clear();
    }
    void certify() {
        if(!full_menu || find(active_key)!=size_t(-1))return;
        Proof p{proofs.size(),task->depth,task->depth+1,wb::canonical(task->board,true),wb::encode(task->reps),excluded};
        for(const auto& [action,id]:excluded)p.required=std::max(p.required,proofs.at(id).required);
        const size_t cost=2*(sizeof(Proof)+active_key.size()+p.fen.size()+p.repetitions.size()+256+excluded.size()*80);
        if(cost>byte_limit-bytes){++refused;return;}
        bytes+=cost;certificates.emplace(active_key,p.id);proofs.push_back(std::move(p));
    }
    void synchronize() {
        const int before=phase;const bool had_task=bool(task);
        sync();
        if(before>=4 && had_task && phase==2){full_menu=true;active_key.clear();excluded.clear();}
        if(tree_generation!=rebuilds) {
            tree.clear();tree_size=tree_cursor=0;tree_generation=rebuilds;
        }
    }
    void index_proof() {
        index_one();
        if(phase==1) {
            tree_size=1;while(tree_size<parts.size())tree_size*=2;
            tree.assign(2*tree_size,0);tree_cursor=0;phase=6;
        }
    }
    void build_one() {
        if(tree_cursor<parts.size())tree[tree_size+tree_cursor]=parts[tree_cursor].mass;
        else if(tree_cursor<parts.size()+tree_size-1) {
            const size_t i=tree_size-1-(tree_cursor-parts.size());tree[i]=tree[2*i]+tree[2*i+1];
        } else {total=tree[1];phase=total>0?1:7;return;}
        ++tree_cursor;
    }
    void erase_part(size_t index,size_t proof) {
        std::ostringstream out;out<<std::setprecision(21)<<"{\"generation\":"<<tree_generation
            <<",\"index\":"<<index<<",\"proof\":"<<proof<<",\"mass\":"<<tree[tree_size+index]<<"}";
        removals.push_back(out.str());++removed;
        size_t i=tree_size+index;tree[i]=0;
        while(i>1){i/=2;tree[i]=tree[2*i]+tree[2*i+1];}
        total=tree[1];
    }
    void choose_proof() {
        total=tree[1];if(!(total>0)){phase=7;return;}
        const Mass draw=std::min(uniform()*total,std::nextafter(total,Mass(0)));
        Mass target=draw;size_t node=1;
        while(node<tree_size){if(target<tree[2*node])node*=2;else{target-=tree[2*node];node=2*node+1;}}
        origin=node-tree_size;const auto& p=parts.at(origin);const auto& n=*b->nodes[p.id];
        const size_t dead=find(key(n.board,n.reps,n.depth));
        task=std::make_unique<wb::Node>(n);origin_depth=n.depth;
        weight=total;actions.clear();factors.clear();accepted=0;steps.clear();excluded.clear();active_key.clear();
        cursor=p.kind==2?n.cursor:0;denominator=1;full_menu=p.kind!=2;
        if(p.kind==2){denominator=0;for(size_t i=cursor;i<n.probabilities.size();++i)denominator+=n.probabilities[i];}
        phase=p.kind==0?4:2;
        source_log_evidence=b->log_evidence;source_upper=total;source_endpoint=b->events.size();
        source_generation=tree_generation;source_base_upper=parts.empty()?0:parts.back().cumulative;
        global_log_weight=source_log_evidence+std::log(source_upper);rejected_path=false;
        std::ostringstream out;out<<std::setprecision(21)<<"{\"kind\":"<<p.kind<<",\"mass\":"<<p.mass
            <<",\"depth\":"<<n.depth<<",\"fen\":"<<std::quoted(wb::canonical(n.board,true))
            <<",\"repetitions\":"<<std::quoted(wb::encode(n.reps))<<",\"remaining\":[";
        if(p.kind==2)for(size_t i=n.cursor;i<n.menu.size();++i){if(i!=n.cursor)out<<',';out<<std::quoted(uci(n.menu[i]));}
        out<<"]}";source=out.str();
        if(dead!=size_t(-1)) {
            // This source was selected under the old mixture. Its zero must
            // remain in the trial denominator; removing it and redrawing here
            // would condition the returned sample on success without correction.
            ++hits;factors.push_back(0);weight=0;rejected_path=true;
            step_record(task->depth,dead);phase=4;
            remove_after_ack=origin;remove_proof=dead;
        }
    }
    void prepare_proof() {
        active_key=key(task->board,task->reps,task->depth);excluded.clear();
        const size_t dead=find(active_key);
        if(dead!=size_t(-1)) {
            ++hits;factors.push_back(0);weight=0;rejected_path=true;
            step_record(task->depth,dead);phase=4;return;
        }
        prepare();
    }
    void scan_proof() {
        if(cursor<task->menu.size()) {
            const size_t i=cursor++;const Move m=task->menu[i];++scans;
            auto [child,reps]=successor(m);const auto& ev=b->events[task->depth];
            const int visits=reps.at(wb::canonical(child,false));
            if(!ev.evidence.matches(child) || (ev.continued && (visits>=3 || !live(child))))return;
            const size_t dead=find(key(child,reps,task->depth+1));
            if(dead!=size_t(-1)){++hits;excluded.emplace_back(uci(m),dead);return;}
            const Mass p=task->probabilities[i];accepted+=p;
            if(uniform()*accepted<p)chosen=m;
            return;
        }
        const Mass z=accepted/denominator;factors.push_back(z);weight*=z;
        if(accepted==0) {
            certify();step_record(task->depth);rejected_path=true;phase=4;return;
        }
        step_record(task->depth);global_log_weight+=std::log(z);
        actions.push_back(uci(chosen));auto [child,reps]=successor(chosen);
        task=std::make_unique<wb::Node>(child,std::move(reps),task->depth+1);
        cursor=0;denominator=1;full_menu=true;active_key.clear();
        phase=task->depth==b->events.size()?4:2;
    }
    void publish_proof() {
        publish_persistent();result.pop_back();std::ostringstream out;
        out<<std::setprecision(21)<<",\"sourceGeneration\":"<<source_generation<<",\"sourceBaseUpper\":"<<source_base_upper
            <<",\"pruneCount\":"<<removals.size()<<",\"proofCount\":"<<proofs.size()<<",\"proofSteps\":[";
        for(size_t i=0;i<steps.size();++i){if(i)out<<',';out<<steps[i];}
        out<<"]}";result+=out.str();
    }
    std::string take_proof() {
        if(!enabled)return take_persistent();
        synchronize();const bool current_index=!dirty;
        auto output=take_persistent();
        if(!output.empty()) {
            // Parent mutation may have rebuilt the index during acknowledgment.
            // In that case leave deletion to a later draw from the fresh index.
            if(remove_after_ack!=size_t(-1) && current_index)
                erase_part(remove_after_ack,remove_proof);
            remove_after_ack=remove_proof=size_t(-1);
        }
        return output;
    }
    size_t advance_proof(double seconds,size_t work) {
        if(!enabled)return advance_persistent(seconds,work);
        if(!std::isfinite(seconds)||seconds<0)throw std::runtime_error("invalid proof sampler deadline");
        if(seconds==0 || work==0)return 0;
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);synchronize();size_t done=0;
        while(result.empty() && done<work && Clock::now()<end && phase!=7) {
            switch(phase) {
                case 0:index_proof();break;case 6:build_one();break;case 1:choose_proof();break;
                case 2:prepare_proof();break;case 3:scan_proof();break;case 4:publish_proof();break;
                default:throw std::runtime_error("invalid proof sampler phase");
            }
            ++done;
        }
        return done;
    }
    std::string state_proof() const {
        auto base=state_persistent();base.pop_back();std::ostringstream out;out<<base
            <<",\"proofs\":"<<proofs.size()<<",\"proofBytes\":"<<bytes<<",\"proofLimit\":"<<byte_limit
            <<",\"proofRefusals\":"<<refused<<",\"proofHits\":"<<hits<<",\"prunedSources\":"<<removed
            <<",\"treeGeneration\":"<<tree_generation<<",\"treeCursor\":"<<tree_cursor
            <<",\"deferredSourceRemoval\":"<<(remove_after_ack!=size_t(-1)?"true":"false")
            <<",\"exhausted\":"<<(phase==7?"true":"false")<<"}";return out.str();
    }
    std::string proof_json() const {
        std::ostringstream out;out<<'[';
        for(size_t i=0;i<proofs.size();++i){if(i)out<<',';const auto& p=proofs[i];
            out<<"{\"id\":"<<p.id<<",\"depth\":"<<p.depth<<",\"required\":"<<p.required
                <<",\"fen\":"<<std::quoted(p.fen)<<",\"repetitions\":"<<std::quoted(p.repetitions)<<",\"children\":[";
            for(size_t j=0;j<p.children.size();++j){if(j)out<<',';out<<'['<<std::quoted(p.children[j].first)<<','<<p.children[j].second<<']';}
            out<<"]}";
        }out<<']';return out.str();
    }
    std::string removals_json() const {std::ostringstream out;out<<'[';for(size_t i=0;i<removals.size();++i){if(i)out<<',';out<<removals[i];}out<<']';return out.str();}
};
}
extern "C" void* xp_create(void* p,unsigned long long seed,int enabled,size_t bytes) {
    try{return new proof_sampler::Sampler(static_cast<wb::Belief*>(p),seed,enabled!=0,bytes);}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void xp_free(void* p){delete static_cast<proof_sampler::Sampler*>(p);}
extern "C" long long xp_advance(void* p,double seconds,size_t work) {
    try{return static_cast<proof_sampler::Sampler*>(p)->advance_proof(seconds,work);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* xp_take(void* p) {
    try{wb::text=static_cast<proof_sampler::Sampler*>(p)->take_proof();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" const char* xp_state(void* p){wb::text=static_cast<proof_sampler::Sampler*>(p)->state_proof();return wb::text.c_str();}
extern "C" const char* xp_proofs(void* p){wb::text=static_cast<proof_sampler::Sampler*>(p)->proof_json();return wb::text.c_str();}
extern "C" const char* xp_removals(void* p){wb::text=static_cast<proof_sampler::Sampler*>(p)->removals_json();return wb::text.c_str();}
extern "C" const char* xp_partition(void* p) {
    try{wb::text=static_cast<proof_sampler::Sampler*>(p)->partition_persistent();return wb::text.c_str();}
    catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
