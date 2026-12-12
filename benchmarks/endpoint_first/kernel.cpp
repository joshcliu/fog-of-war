// Experimental current-endpoint-first schedule; separate qualified-frontier fork;
// frozen implementations and playing bots remain unchanged.
#include "../contextual_search/history.cpp"
#include <deque>
#include <map>
#include <set>
#include <unordered_map>
#include <iomanip>
#include <memory>
#include <tuple>

namespace wb {
using Mass = long double;
using Repetitions = std::map<std::string,int>;
std::string canonical(State s, bool clocks) {
    bool ep=false;
    if(s.ep>=0) moves(s,s.turn,[&](Move m){ep |= s.kind(m.from)==0 && m.to==s.ep
        && m.from%8!=m.to%8 && !(s.occupied()&bit(m.to));});
    if(!ep) s.ep=-1;
    s.promoted=0; s.fullmove=1; if(!clocks) s.halfmove=0;
    return to_fen(s);
}
std::string encode(const Repetitions& reps) {
    std::string text;
    for(const auto& [key,n]:reps) text+=key+"#"+std::to_string(n)+"|";
    return text;
}
Repetitions decode(const std::string& text) {
    Repetitions out; size_t begin=0;
    while(begin<text.size()) {
        size_t end=text.find('|',begin), sep=text.find('#',begin);
        if(end==std::string::npos || sep==std::string::npos || sep>end)
            throw std::runtime_error("invalid repetition serialization");
        auto key=text.substr(begin,sep-begin); int n=std::stoi(text.substr(sep+1,end-sep-1));
        if(n<1 || n>2 || canonical(from_fen(key),false)!=key || out.count(key))
            throw std::runtime_error("invalid repetition entry");
        out[key]=n; begin=end+1;
    }
    return out;
}
struct Event {
    Evidence evidence; std::string own; bool continued;
    Event(std::string view,bool side,std::string action,bool alive)
        : evidence(view,side),own(action),continued(alive) {}
};
struct Node {
    State board; Repetitions reps; size_t depth;
    Mass incoming=0, pending=0, active=0;
    size_t cursor=0; bool queued=false, prepared=false;
    std::vector<Move> menu; std::vector<double> probabilities;
    Node(State s, Repetitions r,size_t d):board(s),reps(std::move(r)),depth(d) {}
};
struct Belief {
    bool side; int model; size_t capacity;
    std::vector<double> odds,head;
    std::vector<Event> events;
    std::vector<std::unique_ptr<Node>> nodes;
    std::vector<size_t> free_ids;
    std::vector<std::unordered_map<std::string,size_t>> layers;
    std::set<std::pair<size_t,size_t>> ready;
    std::set<std::pair<size_t,size_t>> quiescent;
    size_t retired_ahead=0;
    using Priority=std::tuple<Mass,size_t,size_t>;
    std::set<Priority> ranked;
    using DepthPriority=std::tuple<size_t,Mass,size_t>;
    std::set<DepthPriority> deepest;
    size_t catchup_services=0, refinement_services=0, fairness_services=0;
    size_t last_chosen_depth=0, last_choice_kind=0;
    size_t live_nodes=0, peak_nodes=0, retired=0, retired_depth=0;
    bool capacity_blocked=false;
    size_t transitions=0, merges=0, batches=0, services=0, compactions=0;
    Mass rejected=0, log_evidence=0;
    bool failed=false;
    Belief(State s,Repetitions reps,Mass mass,bool white,int mode,size_t cap,
           const double* logits,const double* weights):side(white),model(mode),capacity(cap) {
        if(mode<0 || mode>1 || cap<1) throw std::runtime_error("invalid configuration");
        if(mode) {odds.assign(logits,logits+4096);head.assign(weights,weights+1620);}
        layers.resize(1); add(s,reps,0,mass);
    }
    Priority priority(size_t id) const {
        const auto& n=*nodes[id];
        const Mass next=n.active>0 ? n.active*n.probabilities.at(n.cursor)
            : n.pending*(n.prepared && !n.probabilities.empty()?n.probabilities.front():1.);
        return {next,n.depth,id};
    }
    DepthPriority depth_priority(size_t id) const {
        auto p=priority(id);return {std::get<1>(p),std::get<0>(p),std::get<2>(p)};
    }
    void dequeue(size_t id) {
        auto& n=*nodes[id];
        quiescent.erase({n.depth,id});
        if(n.queued) {ready.erase({n.depth,id});ranked.erase(priority(id));deepest.erase(depth_priority(id));n.queued=false;}
    }
    void enqueue(size_t id) {
        auto& n=*nodes[id];
        if(!n.queued && n.depth<events.size() && (n.active>0 || n.pending>0)) {
            ready.emplace(n.depth,id);ranked.emplace(priority(id));deepest.emplace(depth_priority(id));n.queued=true;
        } else if(n.depth<events.size() && n.active==0 && n.pending==0) {
            quiescent.emplace(n.depth,id);
        }
    }
    bool add(State s,const Repetitions& reps,size_t depth,Mass mass) {
        if(!(mass>0) || !std::isfinite(mass)) throw std::runtime_error("invalid incoming mass");
        auto key=canonical(s,true)+";"+encode(reps);
        auto& layer=layers.at(depth); auto found=layer.find(key); size_t id;
        if(found==layer.end()) {
            if(live_nodes>=capacity) {capacity_blocked=true;return false;}
            if(free_ids.empty()) {id=nodes.size();nodes.emplace_back();}
            else {id=free_ids.back();free_ids.pop_back();}
            nodes[id]=std::make_unique<Node>(s,reps,depth);layer.emplace(std::move(key),id);
            ++live_nodes;peak_nodes=std::max(peak_nodes,live_nodes);
        } else {id=found->second;dequeue(id);++merges;}
        auto& node=*nodes[id];node.incoming+=mass;node.pending+=mass;enqueue(id);return true;
    }
    void append(const std::string& view,const std::string& own,bool alive) {
        if(failed) throw std::runtime_error("failed belief cannot resume");
        const size_t depth=events.size();
        events.emplace_back(view,side,own,alive);layers.emplace_back();
        for(const auto& [key,id]:layers[depth]) enqueue(id);
    }
    void prepare(Node& n) {
        n.prepared=true;
        const auto& ev=events[n.depth]; const bool ours=n.board.turn==side;
        if(ours!=!ev.own.empty() || !live(n.board)) return;
        if(auto it=n.reps.find(canonical(n.board,false));it!=n.reps.end() && it->second>=3) return;
        moves(n.board,n.board.turn,[&](Move m){n.menu.push_back(m);});
        if(ours) {
            n.menu.erase(std::remove_if(n.menu.begin(),n.menu.end(),[&](Move m){return uci(m)!=ev.own;}),n.menu.end());
            n.probabilities.assign(n.menu.size(),1.);
        } else if(!n.menu.empty()) {
            n.probabilities=model ? policy(observation(n.board,n.board.turn),n.board.turn,n.menu,odds.data(),head.data())
                : std::vector<double>(n.menu.size(),1./n.menu.size());
        }
        // Model normalization precedes evidence filtering, never per surviving parent.
        // Sort transitions, not the distribution: no top-k deletion or renormalization.
        std::vector<size_t> order(n.menu.size());
        for(size_t i=0;i<order.size();++i)order[i]=i;
        std::sort(order.begin(),order.end(),[&](size_t a,size_t b){
            return n.probabilities[a]!=n.probabilities[b] ? n.probabilities[a]>n.probabilities[b]
                : uci(n.menu[a])<uci(n.menu[b]);});
        auto menu=n.menu;auto probabilities=n.probabilities;
        for(size_t i=0;i<order.size();++i) {n.menu[i]=menu[order[i]];n.probabilities[i]=probabilities[order[i]];}
    }
    bool retire_one() {
        if(quiescent.empty())return false;
        const auto [depth,id]=*quiescent.begin();const auto& n=*nodes[id];
        if(n.queued || n.active>0 || n.pending>0 || depth>=events.size())
            throw std::runtime_error("unsafe quiescent retirement");
        // All of this node's old contribution is already in successors or
        // rejected mass. Future arrivals reconstruct the state and propagate
        // only their new increment; prior incoming mass is never replayed.
        const auto boundary=ready.empty()?events.size():ready.begin()->first;
        retired_ahead+=depth>=boundary;
        auto& layer=layers[depth];const auto key=canonical(n.board,true)+";"+encode(n.reps);
        if(layer.erase(key)!=1)throw std::runtime_error("missing retiring state key");
        quiescent.erase(quiescent.begin());nodes[id].reset();free_ids.push_back(id);
        --live_nodes;++retired;
        retired_depth=boundary; // Diagnostic work boundary, not a retention barrier.
        return true;
    }
    bool step(int schedule) {
        size_t id;
        last_choice_kind=0;
        if(schedule==5) {
            if(services%8==7) {
                id=ready.begin()->second;++fairness_services;last_choice_kind=3;
            } else if(layers.back().empty()) {
                id=std::get<2>(*deepest.rbegin());++catchup_services;last_choice_kind=1;
            } else {
                id=std::get<2>(*ranked.rbegin());++refinement_services;last_choice_kind=2;
            }
        } else if(schedule>=3 && !(schedule==4 && services%8==7))id=std::get<2>(*ranked.rbegin());
        else {
            auto it=(schedule==0 || ((schedule==2 || schedule==4) && services%8==7))
                ?ready.begin():std::prev(ready.end());id=it->second;
        }
        last_chosen_depth=nodes[id]->depth;
        dequeue(id);auto& n=*nodes[id];++services;
        // Model preparation is an atomic service unit. Re-rank before choosing
        // a successor because pending mass was only an upper priority estimate.
        if(!n.prepared) {prepare(n);enqueue(id);return true;}
        if(n.active==0) {n.active=n.pending;n.pending=0;n.cursor=0;++batches;}
        if(n.menu.empty()) {rejected+=n.active;n.active=0;enqueue(id);return true;}
        const size_t i=n.cursor;const Move m=n.menu.at(i);
        const Mass mass=n.active*n.probabilities.at(i);
        State child=::apply(n.board,m);auto reps=n.reps;
        if(child.halfmove==0 || child.rights!=n.board.rights) reps.clear();
        const int visits=++reps[canonical(child,false)];
        const auto& ev=events[n.depth];
        const bool compatible=ev.evidence.matches(child) && (!ev.continued || (visits<3 && live(child)));
        if(compatible) {
            if(!add(child,reps,n.depth+1,mass)) {
                // Keep the exact parent increment and cursor. A capacity pause
                // is not contradiction and may resume after raising capacity.
                enqueue(id);return false;
            }
        } else rejected+=mass;
        ++n.cursor;++transitions;
        if(n.cursor==n.menu.size()) {n.active=0;n.cursor=0;}
        enqueue(id);return true;
    }
    size_t advance(double seconds,size_t work,int schedule) {
        if(failed || !std::isfinite(seconds) || seconds<0 || schedule<0 || schedule>5) throw std::runtime_error("invalid advance");
        const auto end=Clock::now()+std::chrono::duration<double>(seconds);
        size_t done=0;
        while(done<work && Clock::now()<end) {
            if(retire_one()) {++done;continue;}
            if(ready.empty())break;
            capacity_blocked=false;if(!step(schedule))break;++done;
        }
        return done;
    }
    Mass total() const {
        Mass sum=0;for(const auto& [key,id]:layers.back())sum+=nodes[id]->incoming;return sum;
    }
    void compact() {
        if(failed || !ready.empty()) throw std::runtime_error("cannot compact unfinished mass");
        Mass sum=total(); if(sum==0) return;
        std::vector<Node> keep;keep.reserve(layers.back().size());
        for(const auto& [key,id]:layers.back()) {
            const auto& n=*nodes[id];keep.emplace_back(n.board,n.reps,n.depth);
            keep.back().incoming=keep.back().pending=n.incoming/sum;
        }
        log_evidence+=std::log(sum);nodes.clear();ready.clear();ranked.clear();deepest.clear();free_ids.clear();
        live_nodes=0;retired_depth=events.size();capacity_blocked=false;quiescent.clear();
        for(auto& layer:layers)layer.clear();
        for(const auto& n:keep)add(n.board,n.reps,n.depth,n.incoming);
        ++compactions;
    }
    std::string snapshot() const {
        std::ostringstream out;out<<std::setprecision(21);
        for(const auto& [key,id]:layers.back()) {
            const auto& n=*nodes[id];out<<canonical(n.board,true)<<'\t'<<n.incoming<<'\t'<<encode(n.reps)<<'\n';
        }
        return out.str();
    }
    std::string stats() const {
        std::ostringstream out;out<<std::setprecision(21);
        out<<events.size()<<' '<<live_nodes<<' '<<ready.size()<<' '<<layers.back().size()<<' '
           <<transitions<<' '<<merges<<' '<<batches<<' '<<total()<<' '<<log_evidence<<' '<<compactions;
        return out.str();
    }
    std::string bounds() const {
        Mass unresolved=0;
        for(const auto& ptr:nodes) {
            if(!ptr || ptr->depth==events.size())continue;
            const auto& n=*ptr;unresolved+=n.pending;
            if(n.active>0) {
                Mass suffix=0;for(size_t j=n.cursor;j<n.probabilities.size();++j)suffix+=n.probabilities[j];
                unresolved+=n.active*suffix;
            }
        }
        const Mass current=total(),upper=current+unresolved;
        std::ostringstream out;out<<std::setprecision(21)<<current<<' '<<unresolved<<' '<<upper<<' '
            <<(upper>0?unresolved/upper:-1);return out.str();
    }
};
thread_local std::string text,error;
}
extern "C" const char* wb_error(){return wb::error.c_str();}
extern "C" void* wb_create(const char* fen,const char* repetition,double mass,int white,int model,size_t cap,
                            const double* odds,const double* head) {
    try {initialize(); auto s=from_fen(fen);auto r=wb::decode(repetition);
        if(r.empty())r[wb::canonical(s,false)]=1;
        if(!r.count(wb::canonical(s,false)))throw std::runtime_error("missing current repetition state");
        return new wb::Belief(s,r,mass,white!=0,model,cap,odds,head);
    }catch(const std::exception& e){wb::error=e.what();return nullptr;}
}
extern "C" void wb_free(void* p){delete static_cast<wb::Belief*>(p);}
extern "C" size_t wb_pending(void* p){return static_cast<wb::Belief*>(p)->ready.size();}
extern "C" int wb_append(void* p,const char* view,const char* own,int alive) {
    try {static_cast<wb::Belief*>(p)->append(view,own,alive!=0);return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" long long wb_advance(void* p,double seconds,size_t work,int schedule) {
    try{return static_cast<wb::Belief*>(p)->advance(seconds,work,schedule);}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" int wb_compact(void* p) {
    try{static_cast<wb::Belief*>(p)->compact();return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" int wb_add_seed(void* p,const char* fen,const char* repetition,double mass) {
    try{auto* belief=static_cast<wb::Belief*>(p);
        if(belief->compactions || belief->failed || belief->retired>0)throw std::runtime_error("cannot inject old mass after retirement/compaction/failure");
        auto s=from_fen(fen);auto r=wb::decode(repetition);if(r.empty())r[wb::canonical(s,false)]=1;
        if(!belief->add(s,r,0,mass))throw std::runtime_error("seed exceeds capacity");return 0;}
    catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" const char* wb_snapshot(void* p){wb::text=static_cast<wb::Belief*>(p)->snapshot();return wb::text.c_str();}
extern "C" const char* wb_stats(void* p){wb::text=static_cast<wb::Belief*>(p)->stats();return wb::text.c_str();}
extern "C" const char* wb_mass_bounds(void* p){wb::text=static_cast<wb::Belief*>(p)->bounds();return wb::text.c_str();}
extern "C" int wb_raise_capacity(void* p,size_t capacity) {
    auto* b=static_cast<wb::Belief*>(p);if(capacity<b->capacity) {wb::error="capacity may only increase";return -1;}
    b->capacity=capacity;b->capacity_blocked=false;return 0;
}
extern "C" const char* wb_frontier_stats(void* p) {
    auto* b=static_cast<wb::Belief*>(p);std::ostringstream out;
    out<<b->retired<<' '<<b->peak_nodes<<' '<<b->retired_depth<<' '<<b->capacity_blocked;
    wb::text=out.str();return wb::text.c_str();
}

extern "C" const char* ef_schedule_state(void* p) {
    auto* b=static_cast<wb::Belief*>(p);std::ostringstream out;
    out<<b->services<<' '<<b->catchup_services<<' '<<b->refinement_services<<' '<<b->fairness_services<<' '
       <<b->layers.back().size()<<' '<<(b->ready.empty()?0:b->ready.rbegin()->first)<<' '
       <<(b->ready.empty()?0:b->ready.begin()->first)<<' '<<b->last_chosen_depth<<' '<<b->last_choice_kind;
    wb::text=out.str();return wb::text.c_str();
}
