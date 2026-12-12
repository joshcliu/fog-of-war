// Observation-only fallback and bounded checkpoint recovery.
#pragma once
#include "search.hpp"
#include "knowledge.hpp"

namespace obscuro {
inline bool own_symbol(char c,bool side) {
    return std::string(side?"PNBRQK":"pnbrqk").find(c)!=std::string::npos;
}
inline int infer_ep(const std::string& previous,const std::string& current,bool side) {
    if(previous.empty())return -1;
    for(int s=0;s<64;s++)if(previous[s]!=current[s]&&(own_symbol(previous[s],side)||own_symbol(current[s],side)))return -1;
    int rank=side?4:3,middle_rank=side?5:2,start_rank=side?6:1,result=-1;
    char ours=side?'P':'p',enemy=side?'p':'P';
    for(int file=0;file<8;file++){
        int target=rank*8+file,middle=middle_rank*8+file,start=start_rank*8+file;
        if(current[target]!=enemy||current[middle]!='-')continue;
        if(!((file>0&&current[rank*8+file-1]==ours)||(file<7&&current[rank*8+file+1]==ours)))continue;
        if(std::string("?-").find(previous[target])==std::string::npos||std::string("?-").find(previous[middle])==std::string::npos)continue;
        if((previous[start]!='?'&&previous[start]!=enemy)||(current[start]!='?'&&current[start]!='-'))continue;
        bool consistent=true;
        for(int s=0;s<64;s++)if(s!=start&&s!=target&&previous[s]!='?'&&current[s]!='?'&&previous[s]!=current[s])consistent=false;
        if(!consistent)continue;
        if(result>=0)throw std::runtime_error("Ambiguous en passant observations");
        result=middle;
    }return result;
}
inline std::pair<State,std::vector<Move>> candidates(const std::string& current,bool side,U rights,const std::string& previous={}) {
    Evidence evidence(current,side);State s;s.turn=side;s.pieces=evidence.pieces;s.colors=evidence.colors;s.rights=rights;
    s.ep=infer_ep(previous,current,side);std::vector<Move> list;
    moves(s,side,[&](Move m){
        if(current[m.to]=='?')return;
        if(s.kind(m.from)!=1){
            int df=(m.to%8>m.from%8)-(m.to%8<m.from%8),dr=(m.to/8>m.from/8)-(m.to/8<m.from/8);
            int f=m.from%8+df,r=m.from/8+dr;
            while(r*8+f!=m.to){if(current[r*8+f]=='?')return;f+=df;r+=dr;}
        }
        if(s.kind(m.from)==5&&std::abs(m.to-m.from)==2){
            int home=side?0:56;
            for(int f=m.to>m.from?5:1;f<=(m.to>m.from?6:3);f++)if(current[home+f]!='-')return;
        }list.push_back(m);
    });
    return {s,list};
}
inline double positional(int kind,int square,bool side) {
    int f=square%8,r=square/8,advance=side?r:7-r;
    double center=7-std::abs(3.5-f)-std::abs(3.5-r);
    if(kind==0)return .06*advance+.035*center+.12*std::max(0,advance-3);
    if(kind==1||kind==2)return .08*center+.10*(advance>0);
    if(kind==5)return -.07*advance;
    return .015*center;
}
struct Fallback {
    bool side;U rights;std::string current,previous;std::deque<std::string> recent;
    RNG rng;
    explicit Fallback(bool side_,uint64_t seed):side(side_),rights(bit(side?0:56)|bit(side?7:63)),rng(seed){}
    void observe(const std::string& view) {
        Evidence checked(view,side);(void)checked;
        previous=current;current=view;int home=side?0:56;
        if(view[home+4]!=(side?'K':'k'))rights=0;
        for(int s:{home,home+7})if(view[s]!=(side?'R':'r'))rights&=~bit(s);
    }
    void record(Move move){
        if(current.at(move.from)=='K'||current.at(move.from)=='k')rights=0;
        rights&=~bit(move.from);recent.push_back(uci(move));if(recent.size()>12)recent.pop_front();
    }
    std::vector<std::pair<Move,double>> scores() const {
        static const double values[]={1.,3.2,3.3,5.,9.,100.};
        auto [s,list]=candidates(current,side,rights,previous);
        std::vector<std::pair<Move,double>> result;
        for(auto m:list){
            State after=::apply(s,m);int kind=s.kind(m.from),victim=s.kind(m.to);
            double score=victim<0?0.:values[victim];
            if(kind==0&&m.to==s.ep&&victim<0&&m.from%8!=m.to%8)score+=1.;
            if(m.promotion>=0)score+=values[m.promotion]-1.;
            score+=positional(kind,m.to,side)-positional(kind,m.from,side);
            if(kind==5&&std::abs(m.to-m.from)==2)score+=.4;
            U king=after.pieces[5]&after.colors[side];
            if(!king||attacked(after,__builtin_ctzll(king),!side))score-=1000.;
            if(attacked(after,m.to,!side))score-=values[after.kind(m.to)]*(attacked(after,m.to,side)?.25:.8);
            U enemy_king=after.pieces[5]&after.colors[!side];
            if(enemy_king&&attacked(after,__builtin_ctzll(enemy_king),side))score+=1.2;
            score-=.12*std::count(recent.begin(),recent.end(),uci(m));
            result.emplace_back(m,score);
        }return result;
    }
    Move choose() {
        auto scored=scores();if(scored.empty())throw std::runtime_error("No legal fallback action");
        std::shuffle(scored.begin(),scored.end(),rng);
        return std::max_element(scored.begin(),scored.end(),[](auto& a,auto& b){return a.second<b.second;})->first;
    }
};
inline void observe_pool(Pool& p,const std::string& view,double seconds=0.) {
    if(fb_observe(&p,view.c_str(),seconds)) {
        if(p.error=="deadline")throw Deadline("Belief deadline");
        throw std::runtime_error("Native belief: "+p.error);
    }
}
inline void move_pool(Pool& p,const std::string& move) {
    if(fb_move(&p,move.c_str()))throw std::runtime_error("Native belief: "+p.error);
}
inline void retain(Pool& p,size_t count,RNG& rng) {
    if(count>=p.states.size())return;
    auto indices=sample_indices(p.states.size(),count,rng);
    if(fb_retain(&p,indices.data(),indices.size()))throw std::runtime_error(p.error);
}
inline std::unique_ptr<Pool> clone_pool(Pool& p,size_t count,RNG& rng) {
    auto indices=sample_indices(p.states.size(),count,rng);
    auto ptr=static_cast<Pool*>(fb_clone(&p,indices.data(),indices.size()));
    if(!ptr)throw std::runtime_error("Checkpoint clone: "+p.error);
    return std::unique_ptr<Pool>(ptr);
}
struct Recovery {
    Pool& live;RNG rng;int limit=0,last_attempts=0,attempts=0,successes=0;
    std::vector<std::pair<bool,std::string>> operations; // true = own move
    std::vector<std::pair<size_t,std::unique_ptr<Pool>>> checkpoints;
    Recovery(Pool& pool,const RNG& random):live(pool),rng(random){}
    void record(bool move,const std::string& text){if(limit)operations.emplace_back(move,text);}
    void save(std::optional<size_t> at={}) {
        if(!limit)return;size_t cursor=at.value_or(operations.size());
        for(auto& checkpoint:checkpoints)if(checkpoint.first==cursor)return;
        if(checkpoints.size()==size_t(limit))checkpoints.pop_back();
        auto copy=static_cast<Pool*>(fb_clone(&live,nullptr,0));
        if(!copy)throw std::runtime_error("Checkpoint save: "+live.error);
        checkpoints.emplace_back(cursor,std::unique_ptr<Pool>(copy));
    }
    bool recover(double deadline,size_t retained,int max_attempts=4) {
        last_attempts=0;if(checkpoints.empty())return false;
        for(int attempt=0;attempt<max_attempts;attempt++){
            if(deadline-now()<=.005)break;
            auto& checkpoint=checkpoints[checkpoints.size()-1-size_t(attempt)%checkpoints.size()];
            auto trial=clone_pool(*checkpoint.second,retained,rng);attempts++;last_attempts++;
            try{
                for(size_t i=checkpoint.first;i<operations.size();i++){
                    double remaining=deadline-now();if(remaining<=.002)throw Deadline("Recovery deadline");
                    auto& [move,text]=operations[i];
                    if(move)move_pool(*trial,text);
                    else{
                        try{observe_pool(*trial,text,remaining);}
                        catch(const std::runtime_error& e){
                            if(std::string(e.what())!="Native belief: capacity")throw;
                            retain(*trial,retained,rng);observe_pool(*trial,text,std::max(.001,deadline-now()));
                        }
                    }
                }
                // Swap protocol phase together with positions; failed trials never mutate live.
                std::swap(live,*trial);successes++;return true;
            }catch(const Deadline&){}
            catch(const std::runtime_error& e){
                auto text=std::string(e.what());
                if(text!="Native belief: capacity"&&text!="Native belief: empty")throw;
            }
        }return false;
    }
    size_t size() const {size_t n=0;for(auto& c:checkpoints)n+=c.second->states.size();return n;}
};
#include "deep.hpp"
#include "reserve.hpp"
struct Options {
    bool deep_reserve=false;
    bool adaptive=false,parallel=true,diagnostics=false,paper_v2=false;
    bool king_roots=false,king_retention=false;
    bool queen_probe_opening=false;
    // Optional one-move experiments motivated by public arena replays.
    bool opening_d4=false,opening_black_mix=false;
    bool opponent_model=false,model_uniform=false,threat_retention=false,continuations=false;
    bool threat_search=false;
    int rounds=0,recovery_checkpoints=0;
    size_t worlds=256,capacity=1000000,retained=4096,overflow_sample=0;
    uint64_t seed=1;
    double seconds=1.,risk_guard=-1.,continuation_risk_cap=-1.;
    double fog_blend=.15;
    std::string engine,metrics,fog_model;
};
class Agent {
public:
    bool side;
    Options options;
    Pool belief;
    std::unique_ptr<ReserveHistory> spare;
    Recall recall;Hist history=0;
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    RNG rng,sampling,safety,caution;
    Fallback fallback;
    Recovery recovery;
    ModeledBelief model;
    std::unique_ptr<Search> search;
    std::vector<std::string> observations;
    std::optional<Move> pending_move;
    size_t peak=1;
    bool approximate=false,depleted=false;
    int reductions=0,fallbacks=0,own_moves=0;
    int threat_reductions=0,threat_aborts=0,model_recoveries=0;
    double increment=2.,construction_estimate=.003;
    Metrics last_metrics;
    Agent(bool side_,const Options& opt,bool mock=false):
        side(side_),options(opt),belief(side,opt.capacity),rng(opt.seed),sampling(opt.seed^0x9e3779b97f4a7c15ULL),
        safety(opt.seed^0xd1b54a32d192ed03ULL),
        caution(opt.seed^0xe7037ed1a0b428dbULL),
        fallback(side,rng()),recovery(belief,sampling),model(side,opt.seed^0xa0761d6478bd642fULL) {
        recovery.limit=opt.recovery_checkpoints;
        belief.overflow_sample=opt.overflow_sample;
        belief.overflow_seed=opt.seed;
        if(opt.deep_reserve){
            belief.spare_limit=std::min(size_t(32768),opt.overflow_sample);
            spare=std::make_unique<ReserveHistory>(side,opt.seed);
        }
        model.use_policy=!opt.model_uniform;
        // One engine process and one expansion worker each. Submitted v7 uses two.
        int workers=2;
        if(const char* text=std::getenv("FOW_WORKERS"))workers=std::max(1,std::min(6,std::atoi(text)));
        for(int i=0;i<workers;i++){
            evaluators.push_back(std::make_unique<Evaluator>(opt.engine,mock));
            if(!opt.fog_model.empty())evaluators.back()->load_fog_model(opt.fog_model,opt.fog_blend);
        }
        reset_search();
    }
    void reset_search(){
        search=std::make_unique<Search>(side,recall,evaluators,rng,options.worlds);
        search->paper_v2=options.paper_v2;
        search->king_sampling=options.king_roots;
        search->threat_search=options.threat_search;
        search->opponent_weights=options.opponent_model?&model.weights:nullptr;
    }
    void observe(const std::string& view){observations.push_back(view);}
    void reduce(double deadline,std::optional<size_t> cursor={}) {
        size_t count=std::min({options.retained,std::max(size_t(1),belief.capacity/64),
            size_t(std::max(32.,std::max(0.,deadline-now())*16000))});
        if(deadline-now()>.1+belief.states.size()*1e-7)recovery.save(cursor);
        if(options.threat_retention&&count<belief.states.size()&&deadline-now()>.05){
            try{
                auto indices=threat_sample(belief.states,count,side,sampling,std::min(deadline-.02,now()+.08));
                if(fb_retain(&belief,indices.data(),indices.size()))throw std::runtime_error(belief.error);
                threat_reductions++;
            }catch(const Deadline&){threat_aborts++;retain(belief,count,sampling);}
        }else if(options.king_retention&&count<belief.states.size()&&deadline-now()>.05){
            try{
                auto selected=king_sample(belief.states,count,side,sampling,[](size_t){return true;},deadline-.02);
                std::vector<size_t> indices;for(auto s:selected)indices.push_back(s.index);
                if(fb_retain(&belief,indices.data(),indices.size()))throw std::runtime_error(belief.error);
            }catch(const Deadline&){retain(belief,count,sampling);}
        }else retain(belief,count,sampling);
        approximate=true;reductions++;
    }
    void record_move(Move move) {
        own_moves++;
        if(options.adaptive){pending_move=move;fallback.record(move);}
        else {move_pool(belief,uci(move));if(spare)spare->record(true,uci(move));}
        history=recall.append(history,"a:"+uci(move));
    }
    #include "update.inc"
    Move choose(double remaining) {
        double started=now();
        if(!options.adaptive){
            update_reference_views(started,remaining);
            double elapsed=now()-started;
            auto [move,metrics]=search->solve(belief,history,std::min(options.seconds,std::max(.01,(remaining-elapsed-.5)/2)),options.rounds,options.parallel);
            last_metrics=std::move(metrics);last_metrics.set("beliefSeconds",elapsed);add_metrics();return move;
        }
        double reserve=std::min(.35,std::max(.015,remaining*.15)),hard_end=started+std::max(0.,remaining-reserve);
        double turn_budget=std::min(std::max(0.,remaining-reserve),increment+remaining/35.);
        double turn_end=std::min(hard_end,started+std::max(.01,turn_budget));
        std::vector<std::string> events;
        for(auto& view:observations){fallback.observe(view);history=recall.append(history,"o:"+view);}
        Move move=fallback.choose();bool solved=false;
        if(turn_end-now()<.02){depleted=true;events.push_back("clock-emergency");}
        if(!depleted&&belief.states.size()>8192&&turn_budget<.5){reduce(hard_end);events.push_back("pre-move-clock-reduction");}
        if(pending_move){
            if(options.opponent_model)model.move(*pending_move);
            recovery.record(true,uci(*pending_move));
            if(!depleted)move_pool(belief,uci(*pending_move));
        }pending_move.reset();
        double belief_start=now(),belief_end=std::min(turn_end,belief_start+std::max(.001,turn_budget*.35));
        double model_start=now(),model_end=std::min(belief_end,model_start+.035);
        if(options.opponent_model)for(auto& view:observations)model.observe(view,model_end);
        for(auto& view:observations){
            recovery.record(false,view);if(depleted)continue;
            try{
                double budget=belief_end-now();if(budget<=.002)throw Deadline("No enumeration time");
                observe_pool(belief,view,budget);peak=std::max(peak,belief.states.size());
            }catch(const std::runtime_error& e){
                std::string reason=e.what();
                if(reason=="Native belief: empty"){depleted=true;events.push_back("depleted:empty");continue;}
                if(!dynamic_cast<const Deadline*>(&e)&&reason!="Native belief: capacity")throw;
                reduce(hard_end,recovery.limit?std::optional<size_t>(recovery.operations.size()-1):std::nullopt);
                events.push_back(reason);
                try{observe_pool(belief,view,std::max(.001,std::min(.05,hard_end-now())));peak=std::max(peak,belief.states.size());}
                catch(const std::runtime_error& retry){depleted=true;events.push_back("depleted:"+std::string(retry.what()));}
            }
        }observations.clear();
        if(options.opponent_model){
            if(depleted&&model.valid&&!model.weights.empty()){
                belief.states.clear();for(auto& [state,w]:model.weights)belief.states.push_back(state);
                belief.started=model.started;belief.pending=model.pending;depleted=false;approximate=true;
                model_recoveries++;reset_search();events.push_back("model-belief-recovered");
            }else if(!depleted&&!model.valid)model.seed_from(belief);
        }
        double recovery_start=now();int recovery_attempts=0;
        if(depleted&&recovery.limit&&turn_end-recovery_start>.1){
            double recovery_end=std::min(turn_end-.05,recovery_start+std::min(1.,.2*turn_budget));
            if(recovery.recover(recovery_end,options.retained)){
                depleted=false;approximate=true;reset_search();peak=std::max(peak,belief.states.size());events.push_back("belief-recovered");
            }recovery_attempts=recovery.last_attempts;
        }
        double recovery_seconds=now()-recovery_start,belief_seconds=now()-belief_start;
        double available=turn_end-now();
        last_metrics=Metrics{};
        last_metrics.set("positions",depleted?0:belief.states.size());
        for(auto k:{"rootWorlds","infosets","constructionSeconds","searchSeconds"})last_metrics.set(k,0);
        last_metrics.set("mixedActions",1);
        if(!depleted&&available>=.05){
            search->min_worlds=std::min(options.worlds,size_t(std::max(1.,.4*available/construction_estimate)));
            double search_end=std::min(hard_end,turn_end)-std::min(.03,available*.1);
            for(auto& e:evaluators)e->timeout=std::min(.3,std::max(.01,search_end-now()));
            double search_started=now();
            try{
                auto result=search->solve(belief,history,std::min(options.seconds,available*.5),options.rounds,options.parallel,search_end);
                move=result.first;last_metrics=std::move(result.second);solved=true;
                if(search->fresh_roots){
                    double measured=std::stod(last_metrics.fields.at("constructionSeconds"))/search->fresh_roots;
                    construction_estimate=std::max(.0001,.5*construction_estimate+.5*measured);
                }
            }catch(const Deadline& e){
                events.push_back(std::string("search-deadline:")+search->phase+":"+e.what());
                last_metrics.set("abortedSearchSeconds",now()-search_started);
                last_metrics.set("deadlineOverrunSeconds",std::max(0.,now()-search_end));
                double cleanup=now();reset_search();
                recall.prune({history},std::min(hard_end-.005,now()+.02));
                last_metrics.set("cleanupSeconds",now()-cleanup);
            }
        }
        if(solved&&options.risk_guard>=0&&turn_end-now()>.005){
            double audit_start=now();
            try{
                auto indices=sample_indices(belief.states.size(),512,safety);
                auto& info=*search->actual;
                auto losses=immediate_loss_fractions(belief.states,indices,info.actions,side,std::min(turn_end,now()+.03));
                size_t chosen=0;
                while(chosen<info.actions.size()&&uci(info.actions[chosen])!=uci(move))chosen++;
                if(chosen==info.actions.size())throw std::runtime_error("Safety move outside infoset");
                size_t revised=guarded_choice(chosen,losses,info.utilities,options.risk_guard);
                last_metrics.flag("riskOverride",revised!=chosen);
                last_metrics.set("riskSampleSize",indices.size());
                last_metrics.set("originalLossFraction",losses[chosen]);
                last_metrics.set("guardedLossFraction",losses[revised]);
                last_metrics.text("unguardedMove",uci(move));
                move=info.actions[revised];
                if(revised!=chosen){
                    // The stored CFR blueprint is still used for subgame reuse;
                    // diagnostics distinguish that plan from the executed policy.
                    last_metrics.fields["strategy"]="{"+quote(uci(move))+":1}";
                    last_metrics.set("mixedActions",1);
                }
            }catch(const Deadline&){last_metrics.flag("riskAuditAborted",true);}
            last_metrics.set("riskAuditSeconds",now()-audit_start);
        }
        if(solved&&options.continuations&&turn_end-now()>.01){
            double begin=now();bool gating=false;
            try{
                auto& info=*search->actual;size_t original=0;
                while(original<info.actions.size()&&uci(info.actions[original])!=uci(move))original++;
                if(original==info.actions.size())throw std::runtime_error("Continuation move outside infoset");
                auto result=continuation_choice(belief.states,info.actions,info.utilities,original,safety,std::min(turn_end-.005,now()+.08));
                last_metrics.text("continuationProposedMove",uci(info.actions[result.chosen]));
                if(options.continuation_risk_cap>=0&&result.chosen!=original){
                    gating=true;
                    auto gate=gate_continuation(belief.states,info.actions[original],info.actions[result.chosen],
                                               side,caution,options.continuation_risk_cap,std::min(turn_end-.005,begin+.08));
                    last_metrics.flag("continuationGateRejected",!gate.accepted);
                    last_metrics.set("continuationRiskOriginal",gate.original_loss);
                    last_metrics.set("continuationRiskProposed",gate.proposed_loss);
                    last_metrics.set("continuationRiskWorlds",gate.samples);
                    if(!gate.accepted)result.chosen=original;
                }
                last_metrics.flag("continuationOverride",result.chosen!=original);
                last_metrics.set("continuationWorlds",result.worlds);last_metrics.set("continuationCandidates",result.candidates);
                last_metrics.set("continuationOriginalValue",result.values[original]);
                last_metrics.set("continuationSelectedValue",result.values[result.chosen]);
                last_metrics.text("continuationOriginalMove",uci(move));move=info.actions[result.chosen];
                if(result.chosen!=original){last_metrics.fields["strategy"]="{"+quote(uci(move))+":1}";last_metrics.set("mixedActions",1);}
            }catch(const Deadline&){
                last_metrics.flag("continuationAborted",true);
                if(gating)last_metrics.flag("continuationGateAborted",true);
            }
            last_metrics.set("continuationSeconds",now()-begin);
        }
        std::string requested;
        if(options.queen_probe_opening&&side&&own_moves<2)
            requested=own_moves==0?"c2c4":"d1a4";
        if(options.opening_d4&&side&&own_moves==0)requested="d2d4";
        if(options.opening_black_mix&&!side&&own_moves==0){
            // Independent of the search random stream and sampled once per game.
            RNG opening_rng(options.seed^0x8ebc6af09c88c6e3ULL);
            requested=(opening_rng()&1)?"c7c6":"g8f6";
        }
        if(!requested.empty()){
            auto legal=fallback.scores();
            for(auto& [candidate,score]:legal)if(uci(candidate)==requested){
                (void)score;last_metrics.text("openingOriginalMove",uci(move));
                last_metrics.text("openingRequestedMove",requested);
                bool changed=uci(move)!=requested;last_metrics.flag("openingOverride",changed);
                move=candidate;last_metrics.fields["strategy"]="{"+quote(requested)+":1}";
                last_metrics.set("mixedActions",1);
                // This forced action is not the solved blueprint. Start a new
                // tree next turn, retaining the real observations and own moves.
                if(changed)reset_search();break;
            }
        }
        if(!solved)fallbacks++;
        last_metrics.text("implementation","cpp");last_metrics.set("beliefSeconds",belief_seconds);
        last_metrics.set("recallEntries",recall.links.size());
        last_metrics.flag("approximateBelief",approximate);last_metrics.flag("depleted",depleted);
        last_metrics.set("reductions",reductions);last_metrics.set("fallbacks",fallbacks);
        if(options.threat_retention){last_metrics.set("threatReductions",threat_reductions);last_metrics.set("threatAborts",threat_aborts);}
        if(options.opponent_model){
            last_metrics.set("modelStates",model.weights.size());last_metrics.set("modelResets",model.resets);
            last_metrics.set("modelRecoveries",model_recoveries);last_metrics.set("modelAborts",model.aborts);
            last_metrics.set("modelSecondsTotal",model.seconds);
        }
        last_metrics.set("retainedWorldsLimit",options.retained);last_metrics.flag("fallback",!solved);
        std::string event_json="[";
        for(size_t i=0;i<events.size();i++){if(i)event_json+=",";event_json+=quote(events[i]);}
        last_metrics.fields["resourceEvents"]=event_json+"]";
        last_metrics.set("decisionSeconds",now()-started);last_metrics.set("clockAtPrompt",remaining);last_metrics.set("turnBudget",turn_budget);
        last_metrics.set("recoveryAttempts",recovery_attempts);last_metrics.set("recoverySuccesses",recovery.successes);
        last_metrics.set("recoverySeconds",recovery_attempts?recovery_seconds:0.);last_metrics.set("checkpointPositions",recovery.size());
        add_metrics();return move;
    }
    void add_metrics(){
        if(spare){
            last_metrics.set("reserveBoards",spare->anchor.states.size());
            last_metrics.set("reserveAttempts",spare->attempts);
            last_metrics.set("reserveSuccesses",spare->successes);
            last_metrics.set("lastReserveBoards",spare->last_count);
        }
        if(options.overflow_sample){
            last_metrics.set("overflowSampleLimit",options.overflow_sample);
            last_metrics.set("overflowUpdates",belief.overflow_updates);
            last_metrics.flag("approximateBelief",belief.overflow_updates>0);
        }
        last_metrics.set("beliefPeak",peak);uint64_t calls=0,castles=0;
        for(auto& e:evaluators){calls+=e->calls;castles+=e->castle_fallbacks;}
        last_metrics.set("stockfishCalls",calls);last_metrics.set("castlingEvalFallbacks",castles);
        uint64_t repaired_castles=0;
        for(auto& evaluator:evaluators)repaired_castles+=evaluator->castle_terminal_leaves;
        if(repaired_castles)last_metrics.set("castlingTerminalLeafScores",repaired_castles);
        if(!options.fog_model.empty())last_metrics.set("fogValueBlend",options.fog_blend);
    }
};
}
