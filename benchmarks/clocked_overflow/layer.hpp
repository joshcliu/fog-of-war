// One private operation. The input Pool stays committed at the previous endpoint
// until the output is fully enumerated, deduplicated and materialized.
#pragma once
#include <deque>
#include <memory>
#include <optional>
struct ClockLayer {
    using Boards=std::unordered_set<State,Hash>;
    enum Phase { enumerate, drain_to_sample, publish };
    Pool& pool;
    std::string text;
    bool action, enemy, sampled=false;
    Phase phase=enumerate;
    size_t parent=0, skip=0;
    uint64_t units=0;
    Boards exact;
    CompatibleSample sample;
    std::optional<Evidence> evidence;
    Move own{};
    std::vector<State> output;
    ClockLayer(Pool& source,bool is_action,const std::string& op,bool adopting=false):
        pool(source),text(op),action(is_action),enemy(source.started&&!source.pending),
        sample{source.overflow_sample,source.overflow_seed+source.overflow_updates*0x9e3779b97f4a7c15ULL,{}} {
        if(action)own=parse_move(text);else evidence.emplace(text,pool.side);
        if(!adopting)exact.reserve(action?pool.states.size():std::min(pool.capacity,pool.states.size()*2));
    }
    void adopt(Boards& already_seen,size_t at,size_t consumed){
        exact.swap(already_seen);parent=at;skip=consumed;sampled=true;phase=drain_to_sample;
    }
    void accept(const State& child,bool check,bool mover){
        if(child.halfmove>=100||(check&&!survived(child,mover))||!evidence->matches(child))return;
        if(sampled){sample.offer(child);return;}
        exact.insert(child);
        if(exact.size()>pool.capacity){sampled=true;phase=drain_to_sample;}
    }
    // A parent has at most one board's legal moves. Finish that bounded unit,
    // then yield; a first-overflow handoff may also begin partway through it.
    void expand(){
        const State& board=pool.states[parent++];
        if(action){
            bool legal=false;
            moves(board,board.turn,[&](Move m){legal|=m.from==own.from&&m.to==own.to&&m.promotion==own.promotion;});
            if(!legal)throw std::runtime_error("Inconsistent action set");
            exact.insert(apply(board,own));return;
        }
        size_t ordinal=0;
        if(enemy){
            moves(board,board.turn,[&](Move m){
                if(++ordinal>skip)accept(apply(board,m),true,!pool.side);
            });
        }else if(!skip)accept(board,pool.pending,pool.side);
        skip=0;
    }
    bool step(){
        ++units;
        if(phase==drain_to_sample){
            for(int i=0;i<64&&!exact.empty();++i){
                auto it=exact.begin();sample.offer(*it);exact.erase(it);
            }
            if(exact.empty())phase=enumerate;
            return false;
        }
        if(phase==enumerate){
            if(parent<pool.states.size()){expand();return false;}
            if(!sampled&&exact.empty())throw std::runtime_error("Native belief: empty");
            output.reserve(sampled?sample.kept.size():exact.size());phase=publish;
        }
        for(int i=0;i<64;i++){
            if(sampled&&!sample.kept.empty()){
                auto it=sample.kept.begin();output.push_back(it->board);sample.kept.erase(it);
            }else if(!sampled&&!exact.empty()){
                auto it=exact.begin();output.push_back(*it);exact.erase(it);
            }else{
                pool.states.swap(output);
                if(sampled)++pool.overflow_updates;
                if(!action)pool.started=true;
                pool.pending=action;return true;
            }
        }
        return false;
    }
};
