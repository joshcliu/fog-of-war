// A conservative private-history abstraction, not a reconstructed posterior.
// Included after Fallback in the isolated candidate snapshot.
#pragma once
namespace obscuro {
struct CompactKnowledge {
    bool side,started=false,pending=false;
    std::array<U,6> possible{};
    std::array<int,6> captured{};
    State seen;
    U required=0;
    int total=16,promotions=0,plies=0,observations=0;
    std::string current;
    explicit CompactKnowledge(bool color):side(color) {
        auto initial=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        for(int k=0;k<6;k++)possible[k]=initial.pieces[k]&initial.colors[!side];
        seen=initial;
    }
    std::array<int,6> low() const {
        std::array<int,6> n{8,2,2,2,1,1};
        for(int k=0;k<6;k++)n[k]=std::max(0,n[k]-captured[k]-(k==0?promotions:0));
        return n;
    }
    std::array<int,6> high() const {
        std::array<int,6> n{8,2,2,2,1,1};
        for(int k=0;k<6;k++)n[k]=std::max(0,n[k]-captured[k]+(k>0&&k<5?promotions:0));
        return n;
    }
    void advance() {
        auto next=possible;U blockers=seen.occupied();bool enemy=!side;
        // Union over one possible enemy move, with all other pieces staying.
        // Unknown blockers are removed, which can add moves but not remove truth.
        for(int k=0;k<6;k++){
            U origins=possible[k];
            while(origins){int s=pop(origins);U destinations=0;
                if(k==0){
                    int step=enemy?8:-8,to=s+step;
                    destinations=pawns[enemy][s]; // Includes possible captures/EP.
                    if(to>=0&&to<64&&!(blockers&bit(to))){
                        destinations|=bit(to);
                        int twice=to+step;
                        if(s/8==(enemy?1:6)&&!(blockers&bit(twice)))destinations|=bit(twice);
                    }
                    U last=destinations&(enemy?0xff00000000000000ULL:0xffULL);
                    for(int promoted=1;promoted<=4;promoted++)next[promoted]|=last;
                    destinations&=~(0xffULL|0xff00000000000000ULL);
                }else if(k==1)destinations=knights[s];
                else if(k==5)destinations=kings[s];
                else destinations=slides(s,blockers,k==2||k==4,k==3||k==4);
                next[k]|=destinations;
            }
        }
        U penultimate=enemy?0x00ff000000000000ULL:0x000000000000ff00ULL;
        if(possible[0]&penultimate)promotions=std::min(8,promotions+1);
        int home=enemy?0:56;
        // Rights/path correlations are deliberately relaxed in the abstraction.
        if(possible[5]&bit(home+4)){
            next[5]|=bit(home+2)|bit(home+6);
            if(possible[3]&bit(home))next[3]|=bit(home+3);
            if(possible[3]&bit(home+7))next[3]|=bit(home+5);
        }
        possible=next;required=0;plies++;
    }
    void observe(const std::string& view) {
        Evidence evidence(view,side);
        bool enemy=started&&!pending;
        U old_own=seen.colors[side],old_pawns=seen.pieces[0];
        if(enemy)advance();
        else if(started)required|=seen.colors[!side];
        U missing=old_own&~evidence.ours;
        // Only a non-pawn loss proves the capturer's landing square (EP exception).
        if(enemy&&__builtin_popcountll(missing)==1&&!(missing&old_pawns))required|=missing;
        for(int k=0;k<6;k++){
            U observed=evidence.pieces[k]&evidence.colors[!side];
            if(observed&~possible[k])throw std::runtime_error("Compact abstraction excluded a visible piece");
            possible[k]=(possible[k]&~evidence.known)|observed;
        }
        required&=~evidence.known;
        U support=0;for(auto mask:possible)support|=mask;
        if(required&~support)throw std::runtime_error("Compact capture constraint has no possible type");
        seen=State{};seen.turn=side;seen.pieces=evidence.pieces;seen.colors=evidence.colors;
        current=view;pending=false;started=true;observations++;
    }
    void record(Move move,const Fallback& fallback) {
        auto state=candidates(current,side,fallback.rights,fallback.previous).first;
        int target=move.to,kind=state.kind(target);
        if(state.kind(move.from)==0&&move.to==state.ep&&kind<0&&move.from%8!=move.to%8){
            target=move.to+(side?-8:8);kind=0;
        }
        if(kind>=0){captured[kind]++;total--;}
        for(auto& mask:possible)mask&=~bit(target);
        required&=~bit(target);
        seen=::apply(state,move);pending=true;plies++;
    }
    bool contains(const State& board) const {
        if(board.colors[side]!=seen.colors[side]||__builtin_popcountll(board.colors[!side])!=total)return false;
        auto lo=low(),hi=high();
        for(int k=0;k<6;k++){
            U enemy=board.pieces[k]&board.colors[!side];int n=__builtin_popcountll(enemy);
            if((enemy&~possible[k])||n<lo[k]||n>hi[k])return false;
            if((board.pieces[k]&board.colors[side])!=(seen.pieces[k]&seen.colors[side]))return false;
        }
        return !(required&~board.colors[!side]);
    }
    std::vector<std::pair<int,int>> threats(const State& after,Move move) const {
        std::vector<std::pair<int,int>> result;
        U king=after.pieces[5]&after.colors[side];if(!king)return {{5,-1}};
        int target=__builtin_ctzll(king);
        U removed=bit(move.to);
        if(seen.kind(move.from)==0&&std::abs(move.to%8-move.from%8)==1&&seen.kind(move.to)<0)
            removed|=bit(move.to+(side?-8:8));
        for(int k=0;k<6;k++){
            U candidates_=possible[k]&~removed&~after.colors[side];
            while(candidates_){int s=pop(candidates_);U attacks;
                if(k==0)attacks=pawns[!side][s];
                else if(k==1)attacks=knights[s];
                else if(k==5)attacks=kings[s];
                else attacks=slides(s,after.occupied(),k==2||k==4,k==3||k==4);
                if(attacks&bit(target))result.emplace_back(k,s);
            }
        }
        return result;
    }
};

struct CompactScenarios {
    const CompactKnowledge& knowledge;
    const Fallback& fallback;
    RNG& random;
    std::vector<Move> legal;
    std::vector<State> ordinary,stress;
    std::unordered_set<State,Hash> unique;
    int attempts=0,nodes=0;
    U forbidden=0;
    double deadline;
    CompactScenarios(const CompactKnowledge& k,const Fallback& f,RNG& r,double end):
        knowledge(k),fallback(f),random(r),legal(candidates(f.current,k.side,f.rights,f.previous).second),deadline(end){
        std::sort(legal.begin(),legal.end(),[](Move a,Move b){return uci(a)<uci(b);});
        auto partial=candidates(f.current,k.side,f.rights,f.previous).first;
        // Observable EP proves the preceding double push. Its hidden origin is
        // empty, even though the square/type over-approximation may still allow it.
        if(partial.ep>=0)forbidden=bit(partial.ep+(k.side?8:-8));
    }
    bool add(int force_kind=-1,int force_square=-1,bool stressed=false) {
        attempts++;check_time(deadline);
        auto state=candidates(fallback.current,knowledge.side,fallback.rights,fallback.previous).first;
        state.fullmove=knowledge.plies/2+1;state.halfmove=0;
        if(state.occupied()&forbidden)return false;
        // Enemy rights and fifty-move history are unknown approximation metadata.
        if(force_square>=0){
            if(forbidden&bit(force_square))return false;
            if(state.occupied()&bit(force_square)){
                if(!(state.colors[!knowledge.side]&bit(force_square))||state.kind(force_square)!=force_kind)return false;
            }else if(knowledge.possible[force_kind]&bit(force_square))state.put(force_square,force_kind,!knowledge.side);
            else return false;
        }
        auto lo=knowledge.low(),hi=knowledge.high();std::array<int,6> counts{},need{};
        const int initial[]={8,2,2,2,1,1};int used=0;
        for(int k=0;k<6;k++){
            counts[k]=std::max(lo[k],__builtin_popcountll(state.pieces[k]&state.colors[!knowledge.side]));
            if(counts[k]>hi[k])return false;used+=counts[k];
        }
        if(used>knowledge.total)return false;
        while(used<knowledge.total){
            Vec weights(6);double sum=0;
            for(int k=0;k<6;k++)if(counts[k]<hi[k]){
                weights[k]=1.+4.*std::max(0,initial[k]-knowledge.captured[k]-counts[k]);sum+=weights[k];
            }
            if(sum==0)return false;counts[draw(normalized(weights),random)]++;used++;
        }
        for(int k=0;k<6;k++)need[k]=counts[k]-__builtin_popcountll(state.pieces[k]&state.colors[!knowledge.side]);
        int visits=0;
        std::function<bool(State&)> place=[&](State& s){
            if((++nodes&31)==0)check_time(deadline);
            if(++visits>256)return false;
            U required=knowledge.required&~s.colors[!knowledge.side];
            if(required&forbidden)return false;
            if(required){
                int square=__builtin_ctzll(required);std::vector<int> kinds;
                for(int k=0;k<6;k++)if(need[k]>0&&(knowledge.possible[k]&bit(square)))kinds.push_back(k);
                std::shuffle(kinds.begin(),kinds.end(),random);
                for(int k:kinds){s.put(square,k,!knowledge.side);need[k]--;
                    if(place(s))return true;need[k]++;s.erase(square);
                }return false;
            }
            int kind=-1,best=65;U slots=0;
            for(int k=0;k<6;k++)if(need[k]){
                U available=knowledge.possible[k]&~s.occupied()&~forbidden;int size=__builtin_popcountll(available);
                if(size<need[k])return false;
                if(size<best){best=size;kind=k;slots=available;}
            }
            if(kind<0){
                if(!Evidence(fallback.current,knowledge.side).matches(s)||terminal(s))return false;
                auto actual=actions(s);if(actual.size()!=legal.size())return false;
                for(size_t i=0;i<actual.size();i++)if(uci(actual[i])!=uci(legal[i]))return false;
                return knowledge.contains(s);
            }
            std::vector<int> squares;while(slots)squares.push_back(pop(slots));
            std::shuffle(squares.begin(),squares.end(),random);
            for(int square:squares){s.put(square,kind,!knowledge.side);need[kind]--;
                if(place(s))return true;need[kind]++;s.erase(square);
            }return false;
        };
        if(!place(state)||!unique.insert(state).second)return false;
        (stressed?stress:ordinary).push_back(state);return true;
    }
    void generate() {
        std::vector<std::pair<int,int>> directions;
        auto partial=candidates(fallback.current,knowledge.side,fallback.rights,fallback.previous).first;
        for(auto move:legal){auto t=knowledge.threats(::apply(partial,move),move);directions.insert(directions.end(),t.begin(),t.end());}
        std::sort(directions.begin(),directions.end());directions.erase(std::unique(directions.begin(),directions.end()),directions.end());
        std::shuffle(directions.begin(),directions.end(),random);
        try{
            size_t at=0;
            while(attempts<10000&&(ordinary.size()<64||stress.size()<16)){
                if(ordinary.size()<64)add();
                if(stress.size()<16&&!directions.empty()){
                    auto [kind,square]=directions[at++%directions.size()];add(kind,square,true);
                }
                if(ordinary.size()==64&&(directions.empty()||stress.size()==16))break;
            }
        }catch(const Deadline&){}
    }
};

struct CompactResult {
    Move move;Metrics metrics;
};
inline CompactResult compact_backup(const CompactKnowledge& k,const Fallback& fallback,
                                    Evaluator& evaluator,RNG& random,double deadline,
                                    int test_interrupt_after=-1) {
    double start=now();auto baseline=fallback.scores();
    std::sort(baseline.begin(),baseline.end(),[](const auto& a,const auto& b){return uci(a.first)<uci(b.first);});
    if(baseline.empty())throw std::runtime_error("Compact backup has no legal action");
    auto partial=candidates(fallback.current,k.side,fallback.rights,fallback.previous).first;
    std::vector<bool> safe;int safe_count=0;
    for(auto [move,score]:baseline){bool good=k.threats(::apply(partial,move),move).empty();safe.push_back(good);safe_count+=good;}
    auto choose=[&](const Vec& scores){
        size_t best=baseline.size();
        for(size_t i=0;i<scores.size();i++)if(!safe_count||safe[i])
            if(best==baseline.size()||scores[i]>scores[best])best=i;
        return best;
    };
    Vec base;for(auto [move,score]:baseline)base.push_back(score);
    size_t selected=choose(base);int ordinary_done=0,stress_done=0;
    Vec sums(base.size()),worst(base.size(),1.);
    double budget=std::max(0.,deadline-start);
    CompactScenarios scenarios(k,fallback,random,start+.2*budget);
    if(budget>.002)scenarios.generate();
    std::vector<std::pair<const State*,bool>> queue;
    for(size_t i=0;i<std::max(scenarios.ordinary.size(),scenarios.stress.size());i++){
        if(i<scenarios.ordinary.size())queue.emplace_back(&scenarios.ordinary[i],false);
        if(i<scenarios.stress.size())queue.emplace_back(&scenarios.stress[i],true);
    }
    bool interrupted=false;
    for(auto [state,stress]:queue){
        try{
            check_time(deadline);std::vector<State> children;
            for(auto [move,score]:baseline)children.push_back(::apply(*state,move));
            evaluator.timeout=std::max(.001,deadline-now());
            auto values=evaluator.children(*state,scenarios.legal,children,deadline);
            // Only complete all-action batches modify the current policy.
            check_time(deadline);
            for(size_t i=0;i<values.size();i++){
                double value=values[i]*(k.side?1.:-1.);
                if(!std::isfinite(value))throw std::runtime_error("Non-finite compact leaf value");
            }
            if(stress)stress_done++;else ordinary_done++;
            for(size_t i=0;i<values.size();i++){
                double value=values[i]*(k.side?1.:-1.);
                worst[i]=std::min(worst[i],value);if(!stress)sums[i]+=value;
            }
            if(ordinary_done){Vec scores(base.size());
                for(size_t i=0;i<scores.size();i++)scores[i]=.8*sums[i]/ordinary_done+.2*worst[i];
                selected=choose(scores);
            }
            // Native regression seam only; absent from the live flag/protocol.
            if(test_interrupt_after>=0&&ordinary_done+stress_done>=test_interrupt_after)
                throw Deadline("Injected interruption after complete policy publication");
        }catch(const Deadline&){interrupted=true;break;}
    }
    CompactResult result{baseline[selected].first,{}};auto& m=result.metrics;
    m.text("compactMode",ordinary_done?"abstract-search":"knowledge-only");
    m.set("compactOrdinary",scenarios.ordinary.size());m.set("compactStress",scenarios.stress.size());
    m.set("compactEvaluatedOrdinary",ordinary_done);m.set("compactEvaluatedStress",stress_done);
    m.set("compactAttempts",scenarios.attempts);m.set("compactSafeActions",safe_count);
    m.flag("compactChosenSafe",safe[selected]);m.flag("compactInterrupted",interrupted);
    m.set("compactBudget",budget);m.set("compactSeconds",now()-start);
    m.flag("compactMainBeliefModified",false);m.flag("compactHistoricalValidityClaim",false);
    return result;
}
}
