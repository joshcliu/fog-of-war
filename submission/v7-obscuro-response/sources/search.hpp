// Native port of reference/search.py. Values are from the searching player's side.
#pragma once
#include "client.hpp"
#include "sampler.hpp"
#include "sampling.hpp"
#include "threat_search.hpp"

namespace obscuro {
struct Recall {
    std::map<std::pair<Hist,std::string>,Hist> links;
    Hist next=1;
    Hist append(Hist parent,const std::string& event) {
        auto key=std::make_pair(parent,event);
        auto [it,inserted]=links.emplace(key,next);
        if(inserted)next++;
        return it->second;
    }
    void prune(const std::vector<Hist>& active,double deadline=infinity) {
        // Preserve complete ancestor chains, including the intermediate own
        // action before each observation. IDs are never reused after collection.
        std::unordered_map<Hist,Hist> parents;parents.reserve(links.size());
        uint64_t work=0;
        for(auto& [key,id]:links){
            if((++work&1023)==0&&now()>=deadline)return;
            parents.emplace(id,key.first);
        }
        std::unordered_set<Hist> keep;
        for(Hist id:active)while(id&&keep.insert(id).second){
            if((++work&1023)==0&&now()>=deadline)return;
            id=parents.at(id);
        }
        for(auto it=links.begin();it!=links.end();){
            if((++work&1023)==0&&now()>=deadline)return;
            if(!keep.count(it->second))it=links.erase(it);else ++it;
        }
    }
};
#include "private_reply.hpp"
#include "reply.hpp"
#include "features.hpp"
#include "response_weights.hpp"
struct PRM {
    Vec q,pred,strategy;
    uint64_t updates=0;
    explicit PRM(size_t n,int seed=-1):q(n),pred(n),strategy(n,1./n) {
        if(seed>=0){std::fill(strategy.begin(),strategy.end(),0.);strategy.at(size_t(seed))=1.;}
    }
    void observe(const Vec& utility) {
        double v=dot(strategy,utility);Vec positive(q.size());
        for(size_t a=0;a<q.size();a++){
            pred[a]=utility[a]-v;q[a]=std::max(0.,q[a]+pred[a]);
            positive[a]=std::max(0.,q[a]+pred[a]);
        }
        strategy=normalized(std::move(positive));updates++;
    }
};
using Identity=std::pair<bool,Hist>;
struct Info {
    Identity identity;
    bool player;
    std::vector<Move> actions;
    PRM rm;
    Vec utilities,cf_values,count,mean,m2,selected;
    std::unique_ptr<ThreatAggregate> threats;
    uint64_t visits=0;
    Info(Identity id,std::vector<Move> actions_):identity(id),player(id.first),
        actions(std::move(actions_)),rm(actions.size()),utilities(actions.size()),cf_values(actions.size()),
        count(actions.size(),2.),mean(actions.size()),m2(actions.size(),2.),selected(actions.size()){}
    Vec exploration(const Vec* strategy=nullptr) const {
        Vec support;
        for(double p:strategy?*strategy:rm.strategy)support.push_back(p>0?1.:0.);
        support=normalized(std::move(support));size_t best=0;double bestq=-infinity;
        for(size_t a=0;a<support.size();a++){
            double q=utilities[a]+(m2[a]/count[a])*std::sqrt(double(visits))/(1+selected[a]);
            if(q>bestq){bestq=q;best=a;}
        }
        for(size_t a=0;a<support.size();a++)support[a]=.5*support[a]+.5*(a==best);
        return support;
    }
    void visit(size_t action) {
        visits++;selected.at(action)++;
        for(size_t a=0;a<utilities.size();a++){
            count[a]++;double delta=utilities[a]-mean[a];
            mean[a]+=delta/count[a];m2[a]+=delta*(utilities[a]-mean[a]);
        }
    }
};
struct Node;
using NodePtr=std::shared_ptr<Node>;
struct Node {
    State board;
    std::array<Hist,2> histories{};
    std::shared_ptr<const Trail> trail;
    double value=0.;
    bool terminal=false,fresh=true,expanding=false;
    std::shared_ptr<Info> info;
    std::vector<NodePtr> children; // Empty means unexpanded.
    std::unique_ptr<ThreatNode> threats;
};
struct Root {
    NodePtr node;
    double counter_reach=1.,opponent_reach=1.,gift=0.,sampling_mass=1.;
    std::optional<double> alternate;
    bool fresh=false;
    explicit Root(NodePtr n):node(std::move(n)){}
};
struct Group {
    std::vector<Root> roots;
    Vec chance;
    double alt=0.,prior=0.,reach=0.,value=0.;
    PRM enter{2};
};
inline double value_visit(const NodePtr& node,double deadline,uint64_t& visited) {
    if((++visited&1023)==0)check_time(deadline);
    if(node->children.empty())return node->value;
    double result=0.;
    for(size_t i=0;i<node->children.size();i++)
        if(node->info->rm.strategy[i]>0)result+=node->info->rm.strategy[i]*value_visit(node->children[i],deadline,visited);
    return result;
}
inline double value(const NodePtr& node,double deadline=infinity) {
    check_time(deadline);uint64_t visited=0;return value_visit(node,deadline,visited);
}
using WeightedRoots=std::vector<std::pair<NodePtr,double>>;
inline void cfr_pass(const WeightedRoots& roots,bool player,bool me,bool update=true,double deadline=infinity) {
    struct Accum {Info* info;Vec utility;double mass=0.;};
    std::vector<Accum> accum;std::unordered_map<Info*,size_t> indices;
    double sign=player==me?1.:-1.;uint64_t visited=0;
    std::function<double(const NodePtr&,double)> descend=[&](const NodePtr& node,double reach){
        if((++visited&1023)==0)check_time(deadline);
        node->fresh=false;
        if(node->children.empty())return node->value;
        auto& info=*node->info;const auto& p=info.rm.strategy;
        if(info.player==player){
            Vec action_values;action_values.reserve(p.size());
            for(auto& child:node->children)action_values.push_back(descend(child,reach));
            auto [it,inserted]=indices.emplace(&info,accum.size());
            if(inserted)accum.push_back({&info,Vec(p.size()),0.});
            auto& entry=accum[it->second];entry.mass+=reach;
            for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*reach*action_values[a];
            return dot(p,action_values);
        }
        double result=0.;
        for(size_t a=0;a<p.size();a++)if(p[a]>0)result+=p[a]*descend(node->children[a],reach*p[a]);
        return result;
    };
    for(auto& [node,reach]:roots)if(reach>0)descend(node,reach);
    for(auto& entry:accum){
        auto& info=*entry.info;info.cf_values=entry.utility;
        for(size_t a=0;a<entry.utility.size();a++)info.utilities[a]=entry.mass?entry.utility[a]/entry.mass:0.;
        if(update)info.rm.observe(entry.utility);
    }
}
inline Vec purified(const Vec& strategy,const std::vector<bool>& stable,bool safe) {
    size_t top=size_t(std::max_element(strategy.begin(),strategy.end())-strategy.begin());
    Vec played(strategy.size());
    if(!safe){played[top]=1.;return played;}
    std::vector<size_t> ranked(strategy.size());std::iota(ranked.begin(),ranked.end(),0);
    std::stable_sort(ranked.begin(),ranked.end(),[&](size_t a,size_t b){return strategy[a]>strategy[b];});
    played[top]=strategy[top];int kept=1;
    for(size_t a:ranked)if(a!=top&&stable[a]&&strategy[a]>0&&kept<3){played[a]=strategy[a];kept++;}
    played[top]+=1.-std::accumulate(played.begin(),played.end(),0.);return played;
}

class Search {
    // Every tree read/write is under this mutex while expansion workers run.
    // Stockfish evaluations run outside it. Publication and CFR are serialized.
    mutable std::mutex mutex;
    std::exception_ptr worker_error;
    std::atomic<bool> stop{false};
public:
    bool me;
    Recall& recall;
    std::vector<std::unique_ptr<Evaluator>>& evaluators;
    RNG& rng;
    size_t min_worlds;
    bool paper_v2=false;
    bool pressure_allowed=false;
    bool king_sampling=false;
#include "mobility.inc"
#include "choice.inc"
    bool threat_search=false;
    const StateWeights* opponent_weights=nullptr;
    std::vector<Root> roots;
    std::map<Identity,std::shared_ptr<Info>> infos;
    std::vector<Group> groups;
    std::shared_ptr<Info> actual,selector;
    double previous_value=infinity,hard_deadline=infinity,pmax=0.;
    uint64_t generation=0,iterations=0,expansions=0,step=0;
    uint64_t threat_attempts=0,threat_choices=0,threat_expansions=0,threat_terminals=0;
    uint64_t threat_wins=0,threat_losses=0,threat_draws=0;
    int threat_root_ply=0,threat_max_depth=0;
    size_t carried=0,outside_actual=0,fresh_roots=0;
    std::string phase="idle";
    Search(bool side,Recall& history,std::vector<std::unique_ptr<Evaluator>>& eval,RNG& random,size_t worlds=256):
        me(side),recall(history),evaluators(eval),rng(random),min_worlds(worlds){}

    NodePtr leaf(const State& board,std::array<Hist,2> histories,std::shared_ptr<const Trail> parent={}) {
        auto node=std::make_shared<Node>();node->board=board;node->histories=histories;
        node->trail=std::make_shared<Trail>(Trail{board,parent,parent?parent->depth+1:0});
        auto result=terminal(board);
        if(!result&&repeated(node->trail))result=0.;
        node->value=result.value_or(0.)*(me?1:-1);node->terminal=result.has_value();
        if(threat_search&&!node->terminal){
            check_time(hard_deadline);node->threats=std::make_unique<ThreatNode>();
            node->threats->position=threat_position(board);
        }
        return node;
    }
    bool expand(const NodePtr& node,Evaluator& evaluator) {
        check_time(hard_deadline);
        std::vector<Move> list;std::vector<NodePtr> children;std::vector<State> boards;Vec threat_scores;
        {
            std::lock_guard<std::mutex> guard(mutex);
            if(node->terminal||!node->children.empty()||node->expanding)return false;
            node->expanding=true;
        }
        try {
            list=actions(node->board);
            // Interning histories is also protected; no mutable recall state
            // escapes into the engine call.
            {
                std::lock_guard<std::mutex> guard(mutex);
                for(auto move:list){
                    State board=::apply(node->board,move);auto histories=node->histories;
                    histories[node->board.turn]=recall.append(histories[node->board.turn],"a:"+uci(move));
                    for(bool side:{false,true})histories[side]=recall.append(histories[side],"o:"+observation(board,side));
                    children.push_back(leaf(board,histories,node->trail));boards.push_back(board);
                    if(threat_search){
                        // Terminal values are already exact, so deeper expansion
                        // cannot improve them. Keep all their priority mass zero.
                        auto& child=children.back();
                        threat_scores.push_back(child->terminal?0.:threat_transition(node->threats->position,child->threats->position));
                    }
                }
            }
            auto values=evaluator.children(node->board,list,boards,hard_deadline);
            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)children[i]->value=values[i]*(me?1:-1);
            std::lock_guard<std::mutex> guard(mutex);
            Identity id{node->board.turn,node->histories[node->board.turn]};
            auto entry=infos.find(id);double sign=node->board.turn==me?1.:-1.;
            size_t best=0;
            for(size_t i=1;i<children.size();i++)if(sign*children[i]->value>sign*children[best]->value)best=i;
            if(entry==infos.end()){
                auto info=std::make_shared<Info>(id,list);info->rm=PRM(list.size(),int(best));
                entry=infos.emplace(id,std::move(info)).first;
            }else{
                auto& old=entry->second->actions;
                if(old.size()!=list.size())throw std::runtime_error("Inconsistent infoset actions");
                for(size_t i=0;i<old.size();i++)if(uci(old[i])!=uci(list[i]))throw std::runtime_error("Inconsistent infoset actions");
            }
            node->info=entry->second;node->value=children[best]->value;
            if(threat_search){
                node->threats->scores=std::move(threat_scores);
                if(!node->info->threats)node->info->threats=std::make_unique<ThreatAggregate>(list.size());
                node->info->threats->add(node->board,node->threats->scores);
            }
            node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;return true;
        }catch(...){
            std::lock_guard<std::mutex> guard(mutex);node->expanding=false;throw;
        }
    }
    WeightedRoots weighted_roots(bool gadget) const {
        WeightedRoots result;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)result.emplace_back(g.roots[i].node,g.chance[i]*(gadget?g.reach:1.));
        return result;
    }
    std::vector<Root> harvest(int target_ply,Hist actual_history) {
        if(paper_v2){
            // An opponent infoset with zero new counterfactual reach has zero gift.
            // cfr_pass only visits positive-reach branches of our own strategy.
            for(auto& entry:infos)if(entry.second->player!=me){
                auto& values=entry.second->cf_values;
                std::fill(values.begin(),values.end(),0.);
            }
        }
        cfr_pass(weighted_roots(false),!me,me,false,hard_deadline);
        Vec margins;double root_value=0.;
        for(auto& g:groups){
            double margin=-g.alt;
            for(size_t i=0;i<g.roots.size();i++)margin+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            margins.push_back(margin);root_value+=g.reach*margin;
        }
        std::vector<Root> candidates;
        uint64_t visited=0;
        std::function<void(const NodePtr&,double,double,double)> walk=
        [&](const NodePtr& node,double reach_me,double reach_opp,double gift){
            if((++visited&1023)==0)check_time(hard_deadline);
            if(ply(node->board)==target_ply){
                if(!node->terminal){
                    Root r(node);r.counter_reach=reach_me;r.opponent_reach=reach_opp;
                    r.gift=gift;r.alternate=value(node,hard_deadline)-gift;candidates.push_back(std::move(r));
                }return;
            }
            if(node->children.empty()||ply(node->board)>target_ply)return;
            auto& info=*node->info;double baseline=dot(info.rm.strategy,info.cf_values);
            for(size_t i=0;i<node->children.size();i++){
                double p=info.rm.strategy[i];
                if(info.player==me)walk(node->children[i],reach_me*p,reach_opp,gift);
                else walk(node->children[i],reach_me,reach_opp*p,gift+std::max(0.,baseline-info.cf_values[i]));
            }
        };
        for(size_t gi=0;gi<groups.size();gi++){
            auto& g=groups[gi];
            for(size_t i=0;i<g.roots.size();i++)walk(g.roots[i].node,g.chance[i],g.reach,std::max(0.,margins[gi]-root_value));
        }
        std::unordered_set<Hist> keys;
        for(auto& r:candidates)if(r.node->histories[me]==actual_history)keys.insert(r.node->histories[!me]);
        std::vector<Root> kept;
        for(auto& r:candidates)if(keys.count(r.node->histories[!me]))kept.push_back(std::move(r));
        return kept;
    }
#include "live.inc"
    void construct(const Pool& belief,Hist history) {
        sample_seconds=0.;sample_expired=false;sample_candidates=0;sample_swaps=0;
        generation++;
        phase="harvest";
        auto next=harvest(ply(belief.states.at(0)),history);
        phase="sample";
        std::unordered_set<State,Hash> represented;size_t in_actual=0;
        for(auto& r:next)if(r.node->histories[me]==history){represented.insert(r.node->board);in_actual++;}
        size_t goal=std::min(belief.states.size(),min_worlds);
        auto accept=[&](size_t index){return !represented.count(belief.states[index]);};
        size_t wanted=goal>in_actual?goal-in_actual:0;
        std::vector<SampledState> picked;
        if(sampler_client && wanted)picked=learned_draw(belief,wanted,accept);
        else if(opponent_weights&&!opponent_weights->empty()&&wanted)
            picked=model_sample(belief.states,wanted,*opponent_weights,rng,accept,hard_deadline);
        else if(king_sampling&&wanted)
            picked=king_sample(belief.states,wanted,me,rng,accept,hard_deadline);
        else for(auto index:sample_indices(belief.states.size(),wanted,rng,accept))picked.push_back({index,1.});
        carried=next.size();outside_actual=carried-in_actual;fresh_roots=picked.size();
        for(auto selected:picked){
            auto& board=belief.states[selected.index];std::array<Hist,2> h{};
            h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));
            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;next.push_back(std::move(root));
        }
        if(next.empty())throw std::runtime_error("Empty search root");
        roots=std::move(next);infos.clear();phase="register";
        std::vector<Hist> active{history};uint64_t visited=0;
        std::function<void(const NodePtr&)> reg=[&](const NodePtr& node){
            if((++visited&1023)==0)check_time(hard_deadline);
            active.insert(active.end(),node->histories.begin(),node->histories.end());
            if(node->children.empty())return;
            if(!threat_search)infos[node->info->identity]=node->info;
            else {
                auto [entry,inserted]=infos.emplace(node->info->identity,node->info);
                // Rebuild from the retained tree: discarded worlds lose their
                // votes, and duplicated roots/history paths do not multiply one
                // board's priority. Cached scores avoid rescanning the boards.
                if(inserted)entry->second->threats=std::make_unique<ThreatAggregate>(node->info->actions.size());
                entry->second->threats->add(node->board,node->threats->scores);
            }
            for(auto& c:node->children)reg(c);
        };
        for(auto& r:roots)reg(r.node);
        // Only carried and freshly sampled nodes survive reconstruction. This
        // removes keys belonging to discarded trees without changing recall.
        if(recall.links.size()>100000 && hard_deadline-now()>.1)
            recall.prune(active,std::min(hard_deadline-.02,now()+.05));
        phase="root-evaluation";
        for(auto& r:roots)expand(r.node,*evaluators[0]);
        actual=infos.at({me,history});
        phase="gadget";
        groups.clear();std::unordered_map<Hist,size_t> grouped;
        for(auto& r:roots){
            auto [it,added]=grouped.emplace(r.node->histories[!me],groups.size());
            if(added)groups.emplace_back();
            groups[it->second].roots.push_back(r);
        }
        Vec y,coverage;
        for(auto& g:groups){
            double reach=0.,mass=0.;
            for(auto& r:g.roots){
                g.chance.push_back(r.counter_reach);
                reach=std::max(reach,r.opponent_reach*((king_sampling||opponent_weights||sampler_client)?r.sampling_mass:1.));
            }
            for(auto& r:g.roots)mass+=r.sampling_mass;
            g.chance=normalized(std::move(g.chance));
            for(size_t i=0;i<g.roots.size();i++){
                auto& r=g.roots[i];g.alt+=g.chance[i]*r.alternate.value_or(std::min(r.node->value,previous_value));
            }
            y.push_back(reach);
            // Fresh roots each form a new opponent infoset. Correct their
            // fresh-root prior for stratification. Carried groups keep
            // their original mass (1); their reach/gift machinery is unchanged.
            coverage.push_back(mass/g.roots.size());
        }
        y=normalized(std::move(y));
        coverage=normalized(std::move(coverage));
        for(size_t i=0;i<groups.size();i++)groups[i].prior=.5*(y[i]+((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size()));
        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));
        update_reaches();
    }
    void update_reaches() {
        pmax=0.;for(auto& g:groups)pmax=std::max(pmax,g.enter.strategy[0]);
        for(size_t i=0;i<groups.size();i++){
            auto& g=groups[i];g.reach=pmax*g.prior*g.enter.strategy[0]+(1-pmax)*selector->rm.strategy[i];
        }
    }
    // Caller holds the tree mutex while workers run.
    void iteration() {
        check_time(hard_deadline);
        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);
        Vec enters;
        for(auto& g:groups){
            double entered=0.;for(size_t i=0;i<g.roots.size();i++)entered+=g.chance[i]*value(g.roots[i].node,hard_deadline);
            enters.push_back(entered);
        }
        cfr_pass(weighted_roots(false),!me,me,true,hard_deadline);
        Vec utilities;
        for(size_t i=0;i<groups.size();i++){
            auto& g=groups[i];g.value=enters[i];g.enter.observe({-enters[i],-g.alt});
            utilities.push_back(g.alt-enters[i]);
        }
        selector->utilities=utilities;selector->rm.observe(utilities);update_reaches();iterations++;
    }
    void expand_once(Evaluator& evaluator,RNG& random,std::optional<bool> explorer={}) {
        NodePtr node;bool biased=false;
        {
            std::lock_guard<std::mutex> guard(mutex);
            auto attempt=step++;bool exploring=explorer.value_or(attempt%2==0?me:!me);
            bool priority=threat_search&&threat_attempt(attempt);
            if(priority)threat_attempts++;
            Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);
            reaches=normalized(std::move(reaches));
            Vec distribution=exploring==me?reaches:selector->exploration(&reaches);
            size_t gi=draw(distribution,random);selector->visit(gi);
            auto& g=groups[gi];node=g.roots[draw(g.chance,random)].node;
            while(!node->children.empty()){
                if(node->fresh)return;
                auto& info=*node->info;
                distribution=info.player==exploring?info.exploration():info.rm.strategy;
                if(priority&&!biased&&info.player==exploring&&info.threats){
                    if(auto tactical=info.threats->distribution()){
                        double difference=0.;
                        for(size_t a=0;a<distribution.size();a++)difference+=std::abs(distribution[a]-(*tactical)[a]);
                        if(difference>1e-12){distribution=std::move(*tactical);biased=true;threat_choices++;}
                    }
                }
                size_t action=draw(distribution,random);info.visit(action);node=node->children[action];
            }
            if(node->terminal||node->expanding)return;
        }
        if(expand(node,evaluator)&&biased){
            std::lock_guard<std::mutex> guard(mutex);threat_expansions++;
            threat_max_depth=std::max(threat_max_depth,ply(node->board)-threat_root_ply);
            for(auto& child:node->children)if(child->terminal){
                threat_terminals++;
                if(child->value>0)threat_wins++;else if(child->value<0)threat_losses++;else threat_draws++;
            }
        }
    }
    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,
                                 bool parallel=true,double deadline=infinity) {
        hard_deadline=deadline;double start=now();auto bi=iterations,be=expansions;
        auto bta=threat_attempts,btc=threat_choices,bte=threat_expansions,btt=threat_terminals;
        auto btw=threat_wins,btl=threat_losses,btd=threat_draws;
        threat_root_ply=ply(belief.states.at(0));threat_max_depth=0;
        construct(belief,history);phase="solve";double constructed=now();step=0;stop=false;worker_error=nullptr;
        if(sampler_client)seconds=std::max(.001,seconds-sample_seconds);
        double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;
        int completed=0;std::vector<bool> stable;bool seen=false;
        auto record_support=[&](){
            if(rounds?completed>=rounds/2.:now()>=half){
                if(!seen){stable.assign(actual->actions.size(),true);seen=true;}
                for(size_t i=0;i<stable.size();i++)stable[i]=stable[i]&&actual->rm.strategy[i]>0;
            }
        };
        std::vector<std::array<uint64_t,2>> worker_attempts(evaluators.size(),{0,0});
        std::vector<std::thread> workers;
        auto join=[&](){stop=true;for(auto& t:workers)if(t.joinable())t.join();};
        try{
            if(parallel&&!rounds){
                for(auto& e:evaluators){
                    auto engine=e.get();auto seed=rng();
                    size_t worker=workers.size();
                    workers.emplace_back([&,engine,seed,worker](){
                        RNG random(seed);bool exploring=me;
                        try{while(!stop&&now()<loop_end){
                            if(paper_v2){
                                worker_attempts[worker][exploring==me?0:1]++;
                                expand_once(*engine,random,exploring);
                                exploring=!exploring;
                            }else expand_once(*engine,random);
                        }}
                        catch(const Deadline&){stop=true;}
                        catch(...){std::lock_guard<std::mutex> guard(mutex);worker_error=std::current_exception();stop=true;}
                    });
                }
            }
            while(completed==0||(rounds?completed<rounds:now()<loop_end)){
                {
                    std::lock_guard<std::mutex> guard(mutex);
                    if(worker_error)std::rethrow_exception(worker_error);
                    try{iteration();}catch(const Deadline&){break;}
                    completed++;record_support();
                }
                if(workers.empty()){
                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                }else std::this_thread::yield();
            }
            join();
            if(worker_error)std::rethrow_exception(worker_error);
        }catch(...){join();throw;}
        phase="settle";double settle_end=std::min(now()+seconds*.1,deadline);
        for(int i=0;i<(rounds?10:100000);i++){
            if(now()>=deadline)break;
            try{iteration();}catch(const Deadline&){break;}
            record_support();if(!rounds&&now()>=settle_end)break;
        }
        if(!seen)stable.assign(actual->actions.size(),false);
        phase="final-policy";
        Vec played=purified(actual->rm.strategy,stable,pmax==0.);
        size_t choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());
        WeightedRoots weighted;Vec weights;size_t actual_count=0;
        for(auto& r:roots)actual_count+=r.node->histories[me]==history;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)if(g.roots[i].node->histories[me]==history){
            weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);weights.push_back(g.reach*g.chance[i]);
        }
        weights=normalized(std::move(weights));previous_value=0.;
        for(size_t i=0;i<weighted.size();i++)previous_value+=weights[i]*value(weighted[i].first,hard_deadline);
        Metrics m;m.text("implementation","cpp");
        static const bool hidden = std::getenv("FOGITOS_HIDDEN_MOBILITY") &&
                                   std::string(std::getenv("FOGITOS_HIDDEN_MOBILITY"))=="1";
        if(hidden && pressure_allowed){
            auto revised=mobility_choice(choice,weighted,weights,m);
            if(revised!=choice){
                choice=revised;
                std::fill(played.begin(),played.end(),0.);
                played[choice]=1.;
            }
        }
        if(paper_v2){
            m.flag("paperV2",true);
            for(size_t i=0;i<worker_attempts.size();i++){
                auto label="worker"+std::to_string(i);
                m.set(label+"Own",worker_attempts[i][0]);
                m.set(label+"Opponent",worker_attempts[i][1]);
            }
        }
        static const bool traps=std::getenv("FOGITOS_HIDDEN_REPLY") &&
            std::string(std::getenv("FOGITOS_HIDDEN_REPLY"))=="1";
        if(traps) {
            const size_t revised=hidden_reply_choice(choice,weighted,weights,m);
            if (revised!=choice) {
                choice=revised;
                std::fill(played.begin(),played.end(),0.);
                played[choice]=1.;
            }
        }
        m.set("positions",belief.states.size());m.set("rootWorlds",actual_count);m.set("carriedWorlds",carried);
        m.set("offPathWorlds",outside_actual);m.set("freshWorlds",fresh_roots);m.set("infosets",infos.size());
        m.set("iterations",iterations-bi);m.set("expansions",expansions-be);
        m.set("constructionSeconds",constructed-start);m.set("searchSeconds",now()-start);m.set("pmax",pmax);
        m.set("recallEntries",recall.links.size());
        m.set("sampleCandidates",sample_candidates); m.set("tacticalSwaps",sample_swaps);
        m.set("samplerSeconds",sample_seconds); m.flag("samplerExpired",sample_expired); m.flag("tacticalEnabled",tactical_enabled);
        if(king_sampling)m.text("rootSampling","king");
        if(opponent_weights)m.text("rootSampling","opponent-mixture");
        if(threat_search){
            m.flag("threatSearch",true);m.set("threatPriorityAttempts",threat_attempts-bta);
            m.set("threatPriorityChoices",threat_choices-btc);m.set("threatPriorityExpansions",threat_expansions-bte);
            m.set("threatPriorityTerminalChildren",threat_terminals-btt);
            m.set("threatPriorityWinningTerminalChildren",threat_wins-btw);
            m.set("threatPriorityLosingTerminalChildren",threat_losses-btl);
            m.set("threatPriorityDrawTerminalChildren",threat_draws-btd);
            m.set("threatPriorityMaxExpansionDepth",threat_max_depth);
        }
        m.set("mixedActions",std::count_if(played.begin(),played.end(),[](double p){return p>0;}));
        Metrics strategy;for(size_t i=0;i<played.size();i++)if(played[i]>0)strategy.set(uci(actual->actions[i]),played[i]);
        m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};
    }
};
}
