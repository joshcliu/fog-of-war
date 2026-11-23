// A private-history cursor over an authoritative committed pool. A stack frame
// is one path prefix. New observations extend the same cursor between turns.
struct DeepFirst {
    struct Op {
        bool action, enemy, survival, mover;
        Move own{};
        std::optional<Evidence> view;
    };
    struct Frame {
        State board;
        bool expanded=false;
        std::vector<State> next;
    };
    std::vector<Op> ops;
    std::vector<Frame> path;
    size_t base=SIZE_MAX, roots_seen=0, index=0, stride=1;
    bool started=false, pending=false;
    RNG rng;
    explicit DeepFirst(uint64_t seed):rng(seed^0x26f354a91ULL) {}

    template<class History> void sync(const Pool& p,const History& tracker){
        if(base!=tracker.commits){
            // The complete breadth update now provides a newer anchor.
            base=tracker.commits;path.clear();ops.clear();roots_seen=0;
            started=p.started;pending=p.pending;
            if(!p.states.empty()){
                index=rng()%p.states.size();
                do {stride=1+rng()%p.states.size();} while(std::gcd(stride,p.states.size())!=1);
            }
        }
        while(ops.size()<tracker.queue.size()){
            const auto& q=tracker.queue[ops.size()];
            Op op{q.move,started&&!pending,pending,p.side};
            if(q.move){op.own=parse_move(q.text);pending=true;}
            else {op.view.emplace(q.text,p.side);started=true;pending=false;}
            ops.push_back(std::move(op));
        }
    }
    void children(Frame& f,const Op& op){
        if(op.action){
            moves(f.board,f.board.turn,[&](Move m){
                if(m.from==op.own.from&&m.to==op.own.to&&m.promotion==op.own.promotion)
                    f.next.push_back(apply(f.board,m));
            });
        }else if(op.enemy){
            moves(f.board,f.board.turn,[&](Move m){
                auto s=apply(f.board,m);
                if(s.halfmove<100&&survived(s,!op.mover)&&op.view->matches(s))f.next.push_back(s);
            });
            std::shuffle(f.next.begin(),f.next.end(),rng);
        }else if(f.board.halfmove<100&&(!op.survival||survived(f.board,op.mover))&&op.view->matches(f.board)){
            f.next.push_back(f.board);
        }
        f.expanded=true;
    }
    // Prefer one current endpoint per root to give different histories a turn.
    // Each unit expands at most one board's legal successors.
    template<class History> std::vector<State> find(const Pool& p,const History& tracker,double deadline,
                            size_t limit,uint64_t units=UINT64_MAX){
        sync(p,tracker);
        std::unordered_set<State,Hash> seen;
        std::vector<State> found;
        while(units-- && now()<deadline && found.size()<limit){
            if(path.empty()){
                if(roots_seen==p.states.size())break;
                path.push_back({p.states[index]});
                index=(index+stride)%p.states.size();++roots_seen;
            }
            auto depth=path.size()-1;
            auto& f=path.back();
            if(depth==ops.size()){
                if(seen.insert(f.board).second)found.push_back(f.board);
                path.clear();continue;
            }
            if(!f.expanded)children(f,ops[depth]);
            if(f.next.empty()){path.pop_back();continue;}
            State child=f.next.back();f.next.pop_back();
            path.push_back({child});
        }
        return found;
    }
};
