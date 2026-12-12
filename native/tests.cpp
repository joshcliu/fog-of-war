// Structural checks for search reuse and controller state transitions. Numerical
// CFR and chess evaluation are additionally checked against Python externally.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
namespace {
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
void close_to(double a,double b){require(std::abs(a-b)<1e-10,"Numerical mismatch");}
NodePtr node(const State& s,std::array<Hist,2> h={},double v=0.) {
    auto n=std::make_shared<Node>();n->board=s;n->histories=h;n->value=v;return n;
}
Group group(NodePtr n,double alt=0.,double reach=1.) {
    Group g;g.roots.emplace_back(n);g.chance={1.};g.alt=alt;g.reach=reach;return g;
}
void structural() {
    Pool initial(true,100000);State board=initial.states[0];Recall recall;RNG rng(1);
    std::vector<std::unique_ptr<Evaluator>> eval;eval.push_back(std::make_unique<Evaluator>("",true));
    Search search(true,recall,eval,rng);
    auto actual=node(board,{7,11}),bluff=node(board,{7,12}),other=node(board,{8,13});
    search.groups={group(actual,0.,1./3),group(bluff,0.,1./3),group(other,0.,1./3)};
    auto kept=search.harvest(0,11);
    require(kept.size()==2&&kept[0].node==actual&&kept[1].node==bluff,"Order-two carry");

    auto after=::apply(board,parse_move("e2e4"));
    auto a=node(::apply(after,parse_move("e7e5")),{7,11},-1.);
    auto b=node(::apply(after,parse_move("d7d5")),{7,11},1.);
    auto parent=node(after,{6,10});
    parent->info=std::make_shared<Info>(Identity{false,6},std::vector<Move>(2));
    parent->info->cf_values={999.,999.};parent->children={a,b};
    search.groups={group(parent)};
    kept=search.harvest(2,11);
    require(kept.size()==2,"Gift roots");close_to(kept[0].gift,0.);close_to(kept[1].gift,1.);
    close_to(*kept[0].alternate,-1.);close_to(*kept[1].alternate,0.);
    require(parent->info->rm.updates==0,"Harvest changed blueprint regrets");
    auto unreachable=std::make_shared<Info>(Identity{false,77},std::vector<Move>(2));
    search.infos.emplace(Identity{false,77},unreachable);
    unreachable->cf_values={3.,-2.};
    search.paper_v2=true;search.harvest(2,11);
    require(unreachable->cf_values==Vec{0.,0.},"Unreachable opponent retained stale gift");
    require(parent->info->cf_values!=Vec{0.,0.},"Reachable opponent lost current action values");
    search.paper_v2=false;

    search.groups={group(node(board,{1,11},.8),.3,.5),group(node(board,{2,12},-.2),.3,.5)};
    kept=search.harvest(0,11);close_to(kept.at(0).gift,.5);close_to(*kept[0].alternate,.3);
    Hist h1=recall.append(recall.append(0,"oldA"),"same");
    Hist h2=recall.append(recall.append(0,"oldB"),"same");require(h1!=h2,"Recall collapsed histories");
    Hist old_max=recall.next;
    recall.prune({h1});
    require(recall.append(recall.append(0,"oldA"),"same")==h1,"GC changed active perfect recall");
    Hist rebuilt=recall.append(recall.append(0,"oldB"),"same");
    require(rebuilt>=old_max&&rebuilt!=h1,"GC reused history IDs");

    search.groups.clear();std::array<Hist,2> h{};
    for(bool side:{false,true})h[side]=recall.append(0,"o:"+observation(board,side));
    auto root=search.leaf(board,h);search.expand(root,*eval[0]);
    for(size_t i=0;i<root->children.size();i++){
        auto child=root->children[i];auto ours=recall.append(h[true],"a:"+uci(root->info->actions[i]));
        ours=recall.append(ours,"o:"+observation(child->board,true));
        auto theirs=recall.append(h[false],"o:"+observation(child->board,false));
        require(child->histories==std::array<Hist,2>{theirs,ours},"Observation timing");
    }
    auto trail=root->trail;State s=board;
    for(auto text:{"g1f3","g8f6","f3g1","f6g8","g1f3","g8f6","f3g1","f6g8"}){
        s=::apply(s,parse_move(text));trail=std::make_shared<Trail>(Trail{s,trail,trail->depth+1});
    }
    require(repeated(trail),"Threefold missed");
    s=::apply(s,parse_move("e2e4"));trail=std::make_shared<Trail>(Trail{s,trail,trail->depth+1});
    require(!repeated(trail),"Irreversible repetition");
    State ep=from_fen("k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1"),noep=ep;noep.ep=-1;
    require(!(repetition_key(ep)==repetition_key(noep)),"Pinned EP must distinguish FoW repetition");

    auto p=purified({.4,.3,.2,.1},{true,false,true,true},true);
    close_to(p[0],.7);close_to(p[1],0.);close_to(p[2],.2);close_to(p[3],.1);
    Info info({true,0},std::vector<Move>(2));info.utilities={.7,-.2};info.visit(0);
    require(info.selected==Vec{1,0}&&info.count==Vec{3,3},"Variance action counts");
    close_to(info.mean[0],.7/3);
}
void gadgets() {
    Recall recall;RNG rng(1);std::vector<std::unique_ptr<Evaluator>> eval;
    Search s(true,recall,eval,rng);
    auto info=std::make_shared<Info>(Identity{true,1},std::vector<Move>(2));info->rm=PRM(2,0);
    for(int i=0;i<2;i++){
        auto root=node(State{});root->info=info;
        root->children={node(State{}, {},i?-1.:1.),node(State{}, {},i?1.:-1.)};
        auto g=group(root);g.prior=.5;s.groups.push_back(std::move(g));
    }
    s.selector=std::make_shared<Info>(Identity{false,0},std::vector<Move>(2));s.update_reaches();
    for(int i=0;i<4000;i++)s.iteration();
    require(std::abs(info->rm.strategy[0]-.5)<.015,"Safe gadget equilibrium");
    for(auto& g:s.groups){g.alt=2.;g.roots[0].node->children[0]->value=1.;g.roots[0].node->children[1]->value=-1.;}
    for(int i=0;i<200;i++)s.iteration();
    close_to(s.pmax,1.);require(info->rm.strategy==Vec{1.,0.},"Unsafe gadget policy");
}
void controllers() {
    Options opt;opt.adaptive=true;opt.worlds=4;opt.rounds=2;opt.parallel=false;opt.seconds=.02;opt.recovery_checkpoints=2;
    Agent bot(false,opt,true);State board=bot.belief.states[0];
    bot.observe(observation(board,false));board=::apply(board,parse_move("e2e4"));
    bot.observe(observation(board,false));bot.choose(180.);
    require(bot.search->roots.size()==4,"Adaptive root target");
    bot.recovery.save();bot.depleted=true;
    bot.record_move(parse_move("d7d5"));board=::apply(board,parse_move("d7d5"));
    bot.observe(observation(board,false));board=::apply(board,parse_move("e4d5"));
    bot.observe(observation(board,false));bot.choose(180.);
    require(!bot.depleted&&bot.recovery.successes==1,"Recovery did not resume");
    require(std::find(bot.belief.states.begin(),bot.belief.states.end(),board)!=bot.belief.states.end(),"Recovery lost truth with exhaustive checkpoint");
    require(bot.recovery.operations[bot.recovery.operations.size()-3]==std::make_pair(true,std::string("d7d5")),"Recovery skipped own move");
    for(auto& s:bot.belief.states)require(observation(s,false)==observation(board,false),"Recovery evidence skipped");

    Pool p(true,100000);RNG rng(1);observe_pool(p,observation(p.states[0],true));
    Recovery recovery(p,rng);recovery.limit=2;recovery.save();
    auto before=p.states;bool pending=p.pending,started=p.started;
    recovery.record(false,std::string(64,'?'));
    require(!recovery.recover(now()+1.,64,2)&&recovery.last_attempts==2,"Impossible recovery succeeded");
    require(p.states==before&&p.pending==pending&&p.started==started,"Failed recovery mutated live");
    require(!recovery.recover(now()-1.,64)&&recovery.last_attempts==0,"Expired recovery");

    Agent emergency(true,opt,true);emergency.observe(observation(emergency.belief.states[0],true));
    auto move=emergency.choose(.02);auto legal=actions(emergency.belief.states[0]);
    require(std::any_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(move);}),"Illegal emergency move");
    require(emergency.fallbacks==1&&emergency.search->iterations==0,"Emergency did expensive search");

    Pool limited(false,1);State start=limited.states[0];observe_pool(limited,observation(start,false));
    bool failed=false;
    try{observe_pool(limited,observation(::apply(start,parse_move("e2e4")),false));}
    catch(const std::runtime_error& e){failed=std::string(e.what())=="Native belief: capacity";}
    require(failed&&limited.states.size()==1&&limited.states[0]==start,"Strict capacity not transactional");
}
void overflow_sampling_checks() {
    Pool exact(false,10000);
    State start=exact.states.front();
    auto first=observation(start,false);
    auto view=observation(::apply(start,parse_move("e2e4")),false);
    observe_pool(exact,first);observe_pool(exact,view);
    require(exact.states.size()>4,"Overflow fixture needs multiple compatible successors");
    // At the exact boundary, keep the strict enumerator's ordering as well as its set.
    Pool boundary(false,exact.states.size());boundary.overflow_sample=3;
    observe_pool(boundary,first);observe_pool(boundary,view);
    require(boundary.states==exact.states && !boundary.overflow_updates,"Unexpected pre-cap sampling");
    std::unordered_set<State,Hash> visited;
    for(U seed=0;seed<64;++seed){
        Pool small(false,exact.states.size()-1);small.overflow_sample=3;small.overflow_seed=seed;
        observe_pool(small,first);
        Pool duplicate=small;duplicate.states.push_back(start);
        observe_pool(small,view);observe_pool(duplicate,view);
        require(small.states.size()==3 && small.overflow_updates==1,"Overflow failed to commit bounded sample");
        require(small.states==duplicate.states,"Duplicate paths changed sample");
        CompatibleSample reversed{3,seed,{}};
        for(auto it=exact.states.rbegin();it!=exact.states.rend();++it)reversed.offer(*it);
        for(auto& state:small.states){
            require(std::find(exact.states.begin(),exact.states.end(),state)!=exact.states.end(),"Incompatible sampled board");
            require(std::any_of(reversed.kept.begin(),reversed.kept.end(),[&](auto& e){return e.board==state;}),
                    "Sampling depended on input order");
            visited.insert(state);
        }
        auto old=small.states;
        require(fb_observe(&small,std::string(64,'-').c_str(),0)!=0 && small.error=="empty" &&
                old==small.states && small.overflow_updates==1,"Failed observation corrupted sample");
        auto m=actions(old.front()).front();move_pool(small,uci(m));
        observe_pool(small,observation(::apply(old.front(),m),false));
        require(!small.pending && small.overflow_updates==1 && !small.states.empty(),"Sample did not advance after own move");
    }
    require(visited.size()==exact.states.size(),"Samples omitted compatible positions across seeds");
}
void sampling_checks() {
    overflow_sampling_checks();
    std::vector<State> threats{
        from_fen("k7/8/8/8/8/8/5K2/7r w - - 0 1"),
        from_fen("k6r/8/8/8/8/8/5K2/8 w - - 0 1")};
    auto risks=immediate_loss_fractions(threats,{0,1},{parse_move("f2e1"),parse_move("f2e2")},true);
    close_to(risks[0],.5);close_to(risks[1],0.);
    require(guarded_choice(0,risks,{1.,0.},.05)==1,"Guard missed avoidable sampled exposure");
    require(guarded_choice(0,risks,{1.,0.},.5)==0,"Guard changed an allowed move");
    require(guarded_choice(1,{.5,.5},{1.,0.},0.)==1,"Guard broke a risk tie");
    std::vector<State> population;
    // A 99:1 imbalance: the rare king location must survive coverage sampling,
    // while inverse-inclusion weighting preserves its 1% contribution.
    for(int i=0;i<100;i++){
        State s=from_fen(i==99?"7k/8/8/8/8/8/8/K7 w - - 0 1":"k7/8/8/8/8/8/8/K7 w - - 0 1");
        s.halfmove=i;population.push_back(s);
    }
    RNG rng(42);
    for(int trial=0;trial<50;trial++){
        auto selected=king_sample(population,10,true,rng,[](size_t){return true;});
        std::unordered_set<size_t> unique;double mass=0.,rare=0.;
        for(auto s:selected){unique.insert(s.index);mass+=s.mass;if(s.index==99)rare+=s.mass;}
        require(unique.size()==10,"Stratified sample duplicates");
        close_to(mass,10.);close_to(rare/mass,.01);
    }
    auto filtered=king_sample(population,200,true,rng,[](size_t i){return i>=95;});
    require(filtered.size()==5,"Sampler ignored accept predicate");
    for(auto s:filtered){require(s.index>=95,"Filtered state sampled");close_to(s.mass,1.);}
    auto small=king_sample(population,1,true,rng,[](size_t){return true;});
    require(small.size()==1&&small[0].mass==1.,"Insufficient-budget uniform fallback");
    bool expired=false;
    try{king_sample(population,10,true,rng,[](size_t){return true;},now()-1.);}
    catch(const Deadline&){expired=true;}
    require(expired,"Sampler ignored deadline");
    // Validate integration into both components of the fresh-root prior.
    Pool pool(true,1000);pool.states=population;
    Recall recall;RNG search_rng(9);std::vector<std::unique_ptr<Evaluator>> eval;
    eval.push_back(std::make_unique<Evaluator>("",true));
    Search search(true,recall,eval,search_rng,10);search.king_sampling=true;
    search.construct(pool,recall.append(0,"fixture"));double rare_prior=0.;
    for(auto& g:search.groups)if(g.roots[0].node->board.pieces[5]&g.roots[0].node->board.colors[false]&bit(63))
        rare_prior+=g.prior;
    close_to(rare_prior,.01);
}
void opening_checks() {
    Options opt;opt.adaptive=true;opt.queen_probe_opening=true;opt.rounds=2;opt.worlds=4;opt.parallel=false;
    Agent bot(true,opt,true);State board=bot.belief.states[0];
    bot.observe(observation(board,true));auto first=bot.choose(180.);
    require(uci(first)=="c2c4","White probe did not start c4");
    bot.record_move(first);board=::apply(board,first);bot.observe(observation(board,true));
    board=::apply(board,parse_move("d7d5"));bot.observe(observation(board,true));
    auto second=bot.choose(180.);require(uci(second)=="d1a4","White probe did not follow Qa4");
    require(std::find(bot.belief.states.begin(),bot.belief.states.end(),board)!=bot.belief.states.end(),
            "Opening override corrupted belief tracking");
    if(bot.last_metrics.fields.at("openingOverride")=="true")
        require(bot.search->roots.empty(),"Opening retained an unexecuted blueprint");
    opt.queen_probe_opening=false;opt.opening_d4=true;
    Agent d4(true,opt,true);d4.observe(observation(d4.belief.states[0],true));
    require(uci(d4.choose(180.))=="d2d4","d4 opening not executed");
    opt.opening_d4=false;opt.opening_black_mix=true;
    std::unordered_set<std::string> selected;
    for(int seed=1;seed<=8;seed++){
        opt.seed=seed;Agent mixed(false,opt,true);
        State initial=mixed.belief.states[0];
        mixed.observe(observation(initial,false));
        initial=::apply(initial,parse_move("d2d4"));
        mixed.observe(observation(initial,false));
        auto action=mixed.choose(180.);auto text=uci(action);
        require(text=="c7c6"||text=="g8f6","Black mixture chose outside its support");
        selected.insert(text);mixed.record_move(action);
        initial=::apply(initial,action);mixed.observe(observation(initial,false));
        initial=::apply(initial,parse_move("b1c3"));mixed.observe(observation(initial,false));
        (void)mixed.choose(180.);
        require(!mixed.last_metrics.fields.count("openingRequestedMove"),"Opening repeated on turn two");
        require(std::find(mixed.belief.states.begin(),mixed.belief.states.end(),initial)!=mixed.belief.states.end(),
                "One-move opening corrupted private-history tracking");
    }
    require(selected.size()==2,"Mixture fixture failed to cover both opening families");
}
void knowledge_checks() {
    State a=from_fen("r6k/8/8/8/8/8/8/K7 w - - 0 1");
    State b=from_fen("1r5k/8/8/8/8/8/8/K7 w - - 0 1");
    require(observation(a,true)==observation(b,true),"Hidden-threat fixture is visible");
    auto aa=actions(a),bb=actions(b);require(aa.size()==bb.size(),"Observation action mismatch");
    require(visible_policy(a,aa)==visible_policy(b,bb),"Opponent policy consulted hidden pieces");
    double oracle=0.;
    for(auto s:{a,b}){double best=-infinity;for(auto m:actions(s))best=std::max(best,continuation_leaf(::apply(s,m),true));oracle+=best;}
    require(common_reply_value({a,b},true,infinity)<oracle-.1,"Continuation fused incompatible hidden-state responses");
    require(threat_signature(a,true)!=threat_signature(b,true),"Threat partition missed distinct rook attacks");
    std::vector<State> pool(99,a);pool.push_back(b);RNG rng(17);
    for(int repeat=0;repeat<20;repeat++){
        auto selected=threat_sample(pool,10,true,rng);
        require(selected.size()==10&&std::find(selected.begin(),selected.end(),99)!=selected.end(),"Rare threat omitted");
        require(std::unordered_set<size_t>(selected.begin(),selected.end()).size()==10,"Duplicate threat sample");
    }
    StateWeights prior{{a,.9},{b,.1}};
    auto sampled=model_sample(std::vector<State>{a,b},4000,prior,rng,[](size_t){return true;},infinity);
    double total=0,first=0;for(auto item:sampled){total+=item.mass;if(item.index==0)first+=item.mass;}
    close_to(total,4000.);require(std::abs(first/total-.7)<.04,"Posterior/coverage mixture is biased");
    std::vector<State> danger{from_fen("k7/8/8/8/8/8/5K2/7r w - - 0 1"),
                              from_fen("k6r/8/8/8/8/8/5K2/8 w - - 0 1")};
    auto gate=gate_continuation(danger,parse_move("f2e2"),parse_move("f2e1"),true,rng,0.,infinity);
    require(!gate.accepted&&gate.original_loss==0.&&gate.proposed_loss==.5,"Continuation gate admitted a known risk increase");
    gate=gate_continuation(danger,parse_move("f2e1"),parse_move("f2e2"),true,rng,0.,infinity);
    require(gate.accepted&&gate.proposed_loss<gate.original_loss,"Continuation gate rejected a risk reduction");
    ModeledBelief model(false,8);Pool exact(false,100000);
    State board=exact.states[0];model.observe(observation(board,false));observe_pool(exact,observation(board,false));
    board=::apply(board,parse_move("e2e4"));model.observe(observation(board,false));observe_pool(exact,observation(board,false));
    require(model.valid&&model.weights.size()==exact.states.size(),"Model lost exhaustive first-turn support");
    double mass=0;for(auto& [state,w]:model.weights){mass+=w;require(w>0,"Policy removed broad support");}
    close_to(mass,1.);require(model.weights.count(board),"Model lost actual compatible first move");
    auto move=parse_move("d7d5");model.move(move);board=::apply(board,move);model.observe(observation(board,false));
    require(model.valid&&!model.pending&&model.weights.count(board),"Modeled own-move observation phase broken");
    model.observe(observation(board,false),now()-1.);require(!model.valid&&model.weights.empty(),"Expired model published stale weights");
    Options opt;opt.adaptive=true;opt.opponent_model=true;opt.worlds=4;opt.rounds=2;opt.parallel=false;
    Agent bot(false,opt,true);State start=bot.belief.states[0];bot.observe(observation(start,false));
    start=::apply(start,parse_move("e2e4"));bot.observe(observation(start,false));bot.depleted=true;bot.choose(180.);
    require(!bot.depleted&&bot.model_recoveries==1,"Valid independent model did not recover depleted support");
    require(std::find(bot.belief.states.begin(),bot.belief.states.end(),start)!=bot.belief.states.end(),"Model recovery lost a compatible board");
}
}
int main() {
    initialize();
    try{structural();gadgets();controllers();sampling_checks();opening_checks();knowledge_checks();std::cout<<"Native structural, gadget, repetition, recovery, sampling, opening, knowledge and deadline checks passed\n";}
    catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
