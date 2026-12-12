// Opening decision probe. Only the acting agent and its hypothetical paths enter here.
namespace opening_plans {
using namespace obscuro;
struct MenuValue { std::vector<std::string> menu; Vec sums; };
struct Plan {
    std::map<std::string,MenuValue> views;
    double terminal_sum=0.; size_t modeled=0, count=0;
    double value() const {
        double total=terminal_sum;
        for (const auto& entry:views) total+=*std::max_element(entry.second.sums.begin(),entry.second.sums.end());
        return total/count;
    }
};
struct Sample { std::string view; std::vector<std::string> menu; Vec values; double terminal=0.; bool modeled=false; };
inline void collect(Plan& plan,const Sample& sample){
    ++plan.count;plan.modeled+=sample.modeled;
    if(sample.view.empty()){plan.terminal_sum+=sample.terminal;return;}
    auto& group=plan.views[sample.view];
    if(group.menu.empty()){group.menu=sample.menu;group.sums.assign(sample.values.size(),0.);}
    if(group.menu!=sample.menu)throw std::runtime_error("private next-action menus differ");
    for(size_t i=0;i<group.menu.size();++i)group.sums[i]+=sample.values[i];
}
inline Sample forecast(Agent& agent,const NodePtr& child,double u,double end){
    check_time(end);Sample r; auto& s=*agent.search;
    if(child->terminal){r.terminal=child->value;return r;}
    const auto moves=actions(child->board);
    if(moves.empty())throw std::runtime_error("missing opponent actions");
    auto it=s.infos.find({!s.me,child->histories[!s.me]});
    Vec policy(moves.size(),1./moves.size());
    if(it!=s.infos.end()){
        const auto& info=*it->second;
        if(info.actions.size()!=moves.size())throw std::runtime_error("opponent menu size differs");
        for(size_t i=0;i<moves.size();++i){
            if(uci(info.actions[i])!=uci(moves[i]))throw std::runtime_error("opponent private menu differs");
            policy[i]=.9*info.rm.strategy.at(i)+.1/moves.size();
        }
        r.modeled=true;
    }
    size_t i=0;while(i+1<policy.size() && u>=policy[i]){u-=policy[i];++i;}
    State endpoint=::apply(child->board,moves[i]);
    auto trail=std::make_shared<Trail>(Trail{endpoint,child->trail,child->trail->depth+1});
    double sign=s.me?1.:-1.;auto term=terminal(endpoint);
    if(term || repeated(trail)){r.terminal=sign*term.value_or(0.);return r;}
    r.view=observation(child->board,s.me)+observation(endpoint,s.me);
    const auto menu=actions(endpoint);std::vector<State> boards;
    for(auto m:menu){boards.push_back(::apply(endpoint,m));r.menu.push_back(uci(m));}
    r.values=s.evaluators.front()->children(endpoint,menu,boards,end);
    for(size_t k=0;k<boards.size();++k){
        auto next=std::make_shared<Trail>(Trail{boards[k],trail,trail->depth+1});
        if(!terminal(boards[k]) && repeated(next))r.values[k]=0.;
        r.values[k]*=sign;
    }
    check_time(end);return r;
}
inline Metrics run(Agent& agent,std::string mode,std::string native,uint64_t seed,double seconds){
    auto& s=*agent.search;const double start=now(),end=start+seconds;
    Metrics log;log.text("native",native);log.text("selected",native);
    if(!s.actual || s.actual->identity!=Identity{s.me,agent.history})throw std::runtime_error("stale private root");
    const auto& info=*s.actual;size_t a=info.actions.size(),b=a;
    for(size_t i=0;i<info.actions.size();++i)if(uci(info.actions[i])==native)a=i;
    if(a==info.actions.size())throw std::runtime_error("provisional move absent");
    if(info.utilities.size()==info.actions.size())for(size_t i=0;i<info.actions.size();++i){
        if(i!=a && std::isfinite(info.utilities[i]) && (b==info.actions.size() || info.utilities[i]>info.utilities[b]))b=i;
    }
    std::string choice=native;
    s.hard_deadline=end;
    if(mode=="before" && b<info.actions.size()){
        log.text("alternative",uci(info.actions[b]));std::array<Plan,2> plans;
        std::vector<NodePtr> roots; Vec mass;RNG random(seed);
        try{
            for(const auto& g:s.groups)for(size_t j=0;j<g.roots.size();++j){
                check_time(end);auto node=g.roots[j].node;double w=g.reach*g.chance[j];
                if(node->histories[s.me]!=agent.history || !(w>0.))continue;
                if(node->info!=s.actual || node->children.size()!=info.actions.size())throw std::runtime_error("unexpanded actual root");
                roots.push_back(node);mass.push_back(w);
            }
            if(!roots.empty()){
                std::discrete_distribution<size_t> pick(mass.begin(),mass.end());
                std::set<const Node*> sampled;
                for(unsigned k=0;k<32;++k){
                    auto root=roots[pick(random)];double u=std::generate_canonical<double,53>(random);
                    std::array<Sample,2> pair;
                    for(unsigned j=0;j<2;++j){unsigned index=(j+k+(seed&1))%2;
                        pair[index]=forecast(agent,root->children[index?b:a],u,end);
                    }
                    collect(plans[0],pair[0]);collect(plans[1],pair[1]);sampled.insert(root.get());
                    log.set("distinctPanelRoots",sampled.size());
                }
            }
        }catch(const Deadline&){log.flag("cutoff",true);}
        size_t n=plans[0].count;log.set("pairedDraws",n);log.set("availablePaths",roots.size());
        if(n){
            double x=plans[0].value(),y=plans[1].value();
            log.set("nativeValue",x);log.set("alternativeValue",y);
            log.set("nativeViews",plans[0].views.size());log.set("alternativeViews",plans[1].views.size());
            log.set("nativeModeled",plans[0].modeled);log.set("alternativeModeled",plans[1].modeled);
            if(n>=8 && y-x>=.02)choice=uci(info.actions[b]);
        }
    }
    log.text("selected",choice);log.set("comparisonSeconds",now()-start);
    // Same production post-choice routine uses any unspent allowance in either arm.
    s.window_end=end;
    if(now()<end){
        s.prepare_branches(agent.history,parse_move(choice),log,end+.20);
        s.prepared_roots.clear();s.already_expanded.clear();s.prepared_move.clear();
        try{while(now()<end){s.iteration();if(now()<end)s.expand_once(*s.evaluators.front(),s.rng);
                            if(now()<end)s.expand_once(*s.evaluators.back(),s.rng);}}
        catch(const Deadline&){}
    }
    log.set("elapsed",now()-start);return log;
}
}
