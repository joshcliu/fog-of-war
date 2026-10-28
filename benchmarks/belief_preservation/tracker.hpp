// Independent belief-storage experiments. No opponent weights or new evaluator.
// Exact mode follows Obscuro's separation of full support and sampled roots.
// Backlog mode follows StrangeFish2's saved-parent/private-event replay idea;
// resumable DFS and FoW transitions are our adaptations, not its RBC algorithm.
#pragma once
#include <deque>
#include <limits>

namespace obscuro {
struct PrivateOperation {
    bool own=false, enemy=false, check=false, mover=false;
    Move move{};
    std::optional<Evidence> evidence;
};
struct PrivateJournal {
    bool side,started=false,pending=false;
    std::vector<PrivateOperation> ops;
    explicit PrivateJournal(bool color):side(color){}
    void append(bool own,const std::string& text){
        if(ops.size()>=4096)throw std::runtime_error("Private journal limit; no history discarded");
        PrivateOperation op;op.own=own;
        if(own){op.move=parse_move(text);pending=true;}
        else{
            op.enemy=started&&!pending;op.check=op.enemy||pending;
            op.mover=op.enemy?!side:side;op.evidence.emplace(text,side);
            started=true;pending=false;
        }
        ops.push_back(std::move(op));
    }
};
inline std::vector<Move> preservation_moves(const State& s,const PrivateOperation& op){
    std::vector<Move> list;
    if(op.own){
        bool legal=false;
        moves(s,s.turn,[&](Move a){legal|=a.from==op.move.from&&a.to==op.move.to&&a.promotion==op.move.promotion;});
        if(!legal)throw std::runtime_error("Preserved private history has inconsistent action set");
        list.push_back(op.move);
    }else if(op.enemy)moves(s,s.turn,[&](Move a){list.push_back(a);});
    return list;
}
inline std::optional<State> preservation_child(const State& s,const PrivateOperation& op,
                                              const std::vector<Move>& list,size_t index){
    State child=(op.own||op.enemy)?::apply(s,list.at(index)):s;
    if(!op.own&&(child.halfmove>=100||(op.check&&!survived(child,op.mover))||!op.evidence->matches(child)))return {};
    return child;
}

// Transactional breadth-first exact filtering. A suspended wave retains every
// input, its child cursor and all completed successors. It never calls retain().
// A capacity stall is unresolved work, not evidence of an empty information set.
struct ExactSupport {
    PrivateJournal journal;
    size_t capacity,cursor=0,input=0,child=0;
    bool ready=false,capacity_blocked=false;
    std::vector<State> current,next,exported;
    std::vector<Move> children;
    std::unordered_set<State,Hash> unique;
    uint64_t generated=0,yields=0;
    explicit ExactSupport(bool side,size_t cap):journal(side),capacity(cap){
        Pool initial(side,cap);current=initial.states;
    }
    void append(bool own,const std::string& text){journal.append(own,text);exported.clear();}
    bool complete()const{return cursor==journal.ops.size()&&!cleanup_pending;}
    bool empty()const{return complete()&&current.empty();}
    bool advance(double deadline,size_t max_steps=std::numeric_limits<size_t>::max()){
        capacity_blocked=false;size_t steps=0;
        while(now()<deadline&&steps++<max_steps){
            // Cleanup belongs to the same allowance and can itself be resumed.
            if(cleanup_pending){
                if(!unique.empty()){unique.erase(unique.begin());continue;}
                cleanup_pending=false;continue;
            }
            if(cursor==journal.ops.size())return true;
            const auto& op=journal.ops[cursor];
            if(input==current.size()){
                // An empty current set propagates through future evidence.
                current.swap(next);next.clear();cursor++;input=0;child=0;ready=false;
                cleanup_pending=true;continue;
            }
            if(!ready){children=preservation_moves(current[input],op);child=0;ready=true;}
            size_t count=(op.own||op.enemy)?children.size():1;
            if(child==count){input++;child=0;ready=false;children.clear();continue;}
            auto result=preservation_child(current[input],op,children,child);
            if(result&&unique.find(*result)==unique.end()){
                if(next.size()>=capacity){capacity_blocked=true;return false;}
                unique.insert(*result);next.push_back(*result);
            }
            child++;generated++;
        }
        yields++;return complete();
    }
    bool publish(Pool& pool,double deadline){
        if(!complete()||current.empty())return false;
        while(exported.size()<current.size()){
            if(now()>=deadline)return false;
            exported.push_back(current[exported.size()]);
        }
        pool.states.swap(exported);exported.clear();pool.started=journal.started;pool.pending=journal.pending;
        pool.error.clear();return true;
    }
    bool cleanup_pending=false;
};

// Saved parents are replayed through the full private journal, newest first.
// Only current-endpoint descendants enter active. Every unfinished DFS sibling
// stays in a frame; no whole intermediate successor generation is materialized.
struct DeferredSupport {
    struct Frame {
        State state;size_t cursor=0,child=0;bool ready=false;
        std::vector<Move> children;
        Frame(const State& s,size_t at):state(s),cursor(at){}
    };
    struct Row {
        std::vector<State> states;size_t cursor=0;
        std::deque<Frame> stack;
        bool foreground=true;
    };
    PrivateJournal journal;
    size_t capacity,target=1000,minimum=30,active_cursor=0,stored_states=1;
    std::vector<State> active;
    std::unordered_set<State,Hash> unique;
    std::deque<Row> rows;
    bool cleanup_pending=false,capacity_blocked=false;
    uint64_t generated=0,yields=0,archived_emissions=0;
    explicit DeferredSupport(bool side,size_t cap):journal(side),capacity(cap){
        Pool initial(side,cap);Row first;first.states=initial.states;rows.push_back(std::move(first));
    }
    void append(bool own,const std::string& text){
        if(!active.empty()){
            for(auto& row:rows)row.foreground=false;
            Row row;row.cursor=active_cursor;row.states.swap(active);rows.push_back(std::move(row));
            cleanup_pending=true;
        }
        journal.append(own,text);active_cursor=journal.ops.size();
    }
    bool complete()const{return rows.empty()&&!cleanup_pending;}
    bool empty()const{return complete()&&active.empty();}
    size_t stored()const{return stored_states;}
    size_t oldest()const{
        size_t at=journal.ops.size();
        for(const auto& row:rows){if(!row.states.empty())at=std::min(at,row.cursor);
            for(const auto& f:row.stack)at=std::min(at,f.cursor);}
        return journal.ops.size()-at;
    }
    bool advance(double deadline,size_t max_steps=std::numeric_limits<size_t>::max(),bool drain=false){
        capacity_blocked=false;size_t steps=0;
        // The first/newest row supplies the foreground set up to target. Only
        // if it falls below minimum do older rows get replenishment time.
        while(now()<deadline&&steps++<max_steps){
            if(cleanup_pending){
                if(!unique.empty()){unique.erase(unique.begin());continue;}
                cleanup_pending=false;
            }
            if(rows.empty())return true;
            if(!drain&&(active.size()>=target||(!rows.back().foreground&&active.size()>=minimum)))return false;
            auto& row=rows.back();
            if(row.stack.empty()){
                if(row.states.empty()){rows.pop_back();continue;}
                row.stack.emplace_back(row.states.back(),row.cursor);row.states.pop_back();continue;
            }
            auto& frame=row.stack.back();
            if(frame.cursor==journal.ops.size()){
                if(unique.find(frame.state)==unique.end()){
                    if(active.size()>=capacity){capacity_blocked=true;return false;}
                    unique.insert(frame.state);active.push_back(frame.state);stored_states++;
                    if(row.cursor+3<journal.ops.size())archived_emissions++;
                }
                row.stack.pop_back();stored_states--;continue;
            }
            const auto& op=journal.ops[frame.cursor];
            if(!frame.ready){frame.children=preservation_moves(frame.state,op);frame.child=0;frame.ready=true;}
            size_t count=(op.own||op.enemy)?frame.children.size():1;
            if(frame.child==count){row.stack.pop_back();stored_states--;continue;}
            auto result=preservation_child(frame.state,op,frame.children,frame.child);
            // Only the stack for this parent grows during expansion. The
            // bounded journal limits its depth; archived parents never multiply.
            if(result&&stored_states>=capacity+4096){capacity_blocked=true;return false;}
            size_t next_cursor=frame.cursor+1;frame.child++;generated++;
            if(result){row.stack.emplace_back(*result,next_cursor);stored_states++;}
        }
        yields++;return complete();
    }
    bool publish(Pool& pool,double deadline){
        if(cleanup_pending||active.empty()||now()>=deadline)return false;
        // Live active set is at most 1000 outside explicit offline drain tests.
        pool.states=active;pool.started=journal.started;pool.pending=journal.pending;pool.error.clear();return true;
    }
};

struct PreservedBelief {
    int mode; // 0 disabled, 1 exact complete set, 2 saved-parent backlog
    std::unique_ptr<ExactSupport> exact;
    std::unique_ptr<DeferredSupport> deferred;
    bool published=false;uint64_t calls=0,prior_yields=0;
    double seconds=0;
    explicit PreservedBelief(bool side,size_t capacity,int kind):mode(kind){
        if(mode==1)exact=std::make_unique<ExactSupport>(side,capacity);
        if(mode==2)deferred=std::make_unique<DeferredSupport>(side,capacity);
    }
    void append(bool own,const std::string& text){
        published=false;
        if(exact)exact->append(own,text);
        if(deferred)deferred->append(own,text);
    }
    bool update(Pool& live,double deadline){
        double start=now();calls++;
        if(exact){exact->advance(deadline-.005);published=exact->publish(live,deadline);}
        if(deferred){deferred->advance(deadline-.005);published=deferred->publish(live,deadline);}
        seconds=now()-start;return published;
    }
    Metrics metrics()const{
        Metrics m;m.text("preservationMode",mode==1?"exact":"backlog");
        m.flag("preservationPublished",published);m.set("preservationSeconds",seconds);
        m.flag("preservationComplete",exact?exact->complete():deferred->complete());
        m.flag("preservationProvenEmpty",exact?exact->empty():deferred->empty());
        m.flag("preservationCapacityBlocked",exact?exact->capacity_blocked:deferred->capacity_blocked);
        m.set("preservationOperations",exact?exact->journal.ops.size():deferred->journal.ops.size());
        m.set("preservationYields",exact?exact->yields:deferred->yields);
        m.set("preservationGenerated",exact?exact->generated:deferred->generated);
        m.set("preservationUnfinished",exact?exact->journal.ops.size()-exact->cursor:deferred->rows.size());
        m.set("preservationActive",exact?exact->current.size():deferred->active.size());
        m.set("preservationArchivedEmissions",deferred?deferred->archived_emissions:0);
        m.set("preservationStored",exact?exact->current.size()+exact->next.size():deferred->stored());
        m.set("preservationOldestOperations",deferred?deferred->oldest():0);
        return m;
    }
};
}
