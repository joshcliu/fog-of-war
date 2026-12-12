// Included inside namespace obscuro, after the frozen Pool helpers.
struct ClockTracker {
    struct Operation { bool move; std::string text; };
    std::deque<Operation> queue;
    std::unique_ptr<ClockLayer> layer;
    Pool witnesses;
    RNG witness_rng;
    size_t width,commits=0,resumes=0,pauses=0,witness_at=0;
    uint64_t work=0;
    explicit ClockTracker(Pool& p,size_t breadth):
        witnesses(p.side,65536),witness_rng(p.overflow_seed^0x912aa8379ULL),width(breadth) {
        witnesses.states.clear();
    }
    void adopt(Pool& p,const std::string& view,ClockLayer::Boards& seen,size_t index,size_t ordinal){
        layer=std::make_unique<ClockLayer>(p,false,view,true);
        // Every entry already matched this exact private observation.
        for(auto it=seen.begin();it!=seen.end()&&witnesses.states.size()<width;++it)witnesses.states.push_back(*it);
        witnesses.started=true;witnesses.pending=false;
        queue.push_back({false,view});witness_at=1;
        layer->adopt(seen,index,ordinal);
    }
    void advance_witness(bool move,const std::string& text){
        ++witness_at;
        if(witnesses.states.empty())return;
        if(move){move_pool(witnesses,text);return;}
        if(fb_observe(&witnesses,text.c_str(),0)){
            if(witnesses.error!="empty")throw std::runtime_error(witnesses.error);
            witnesses.states.clear();return;
        }
        retain(witnesses,width,witness_rng);
    }
    bool witness_current() const {return !witnesses.states.empty()&&witness_at==commits+queue.size();}
    void append(bool move,const std::string& text){
        bool current=witness_current();
        queue.push_back({move,text});
        if(current)advance_witness(move,text);
    }
    void refresh(const Pool& p){
        witness_at=commits;
        witnesses.states.clear();
        for(auto i:sample_indices(p.states.size(),width,witness_rng))witnesses.states.push_back(p.states[i]);
        witnesses.started=p.started;witnesses.pending=p.pending;
    }
    // stepLimit is a deterministic regression-test control. Live play uses time.
    void advance(Pool& p,double deadline,uint64_t stepLimit=UINT64_MAX){
        if(layer&&layer->units)++resumes;
        uint64_t taken=0;
        while(!queue.empty()&&taken<stepLimit&&now()<deadline){
            if(!witnesses.states.empty()&&witness_at<commits+queue.size()){
                const auto& op=queue.at(witness_at-commits);
                advance_witness(op.move,op.text);
                if(now()>=deadline)break;
            }
            if(!layer)layer=std::make_unique<ClockLayer>(p,queue.front().move,queue.front().text);
            ++taken;++work;
            if(layer->step()){
                layer.reset();queue.pop_front();++commits;
                if(queue.empty()||witnesses.states.empty()||witness_at<commits)refresh(p);
            }
        }
        if(!queue.empty())++pauses;
    }
};
