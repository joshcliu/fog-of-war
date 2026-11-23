// One native executable for the strict reconstruction and adaptive extension.
// The existing C ABI remains separately buildable for Python oracle comparisons.
#include "belief.cpp"
#include "adaptive.hpp"
#include <filesystem>

using namespace obscuro;

namespace {
// Explicit, offline diagnostics. Never enabled by the arena protocol or launcher.
int probe(const std::string& kind,const std::string& engine,const Options* options=nullptr) {
    if(kind=="reserve-stream"){
        std::string line;std::getline(std::cin,line);
        if(line!="white" && line!="black")throw std::runtime_error("Missing private side");
        Agent actor(line=="white",*options,true);
        while(std::getline(std::cin,line)){
            if(line.rfind("move ",0)==0)actor.record_move(parse_move(line.substr(5)));
            else if(line.rfind("update ",0)==0){
                actor.update_reference_views(now(),std::stod(line.substr(7)));
                Metrics m;m.set("positions",actor.belief.states.size());m.set("overflow",actor.belief.overflow_updates);
                m.set("recovered",actor.spare?actor.spare->successes:0);std::cout<<m.json()<<std::endl;
            }else actor.observe(line);
        }
        return 0;
    }
    if(kind=="overflow-replay"){
        // Private observation and own-action stream. No opponent moves or true boards.
        std::string line;
        if(!std::getline(std::cin,line)||(line!="white"&&line!="black"))throw std::runtime_error("Expected replay side");
        Pool pool(line=="white",options->capacity);
        pool.overflow_seed=options->seed;pool.overflow_sample=options->overflow_sample;
        while(std::getline(std::cin,line)){
            if(line.rfind("move ",0)==0){move_pool(pool,line.substr(5));continue;}
            observe_pool(pool,line);
            Metrics m;m.set("positions",pool.states.size());m.set("overflowUpdates",pool.overflow_updates);
            std::cout<<m.json()<<std::endl;
        }
        return 0;
    }
    if(kind=="opponent-policy"){
        std::string line;
        while(std::getline(std::cin,line)){
            std::istringstream in(line);std::string actual,fen;in>>actual;std::getline(in,fen);
            auto s=from_fen(fen);auto list=actions(s);auto p=opponent_policy(s,list);Metrics m;
            size_t at=0;while(at<list.size()&&uci(list[at])!=actual)at++;
            if(at==list.size())throw std::runtime_error("Illegal policy audit action");
            m.set("modeledProbability",p[at]);m.set("uniformProbability",1./list.size());
            m.set("actions",list.size());m.text("actual",actual);
            double brier=1.-2*p[at];for(auto v:p)brier+=v*v;
            m.set("modeledBrier",brier);m.set("uniformBrier",1.-1./list.size());
            std::cout<<m.json()<<std::endl;
        }return 0;
    }
    if(kind=="belief-audit"){
        // Offline only. Truth is used to measure coverage after reconstruction;
        // it is never used by tracking, sampling, search, or the live protocol.
        int side,stratified;size_t capacity,retained;uint64_t seed;
        std::cin>>side>>capacity>>retained>>seed>>stratified;
        Pool pool(side,capacity);RNG rng(seed);bool approximate=false;int reductions=0;
        std::string line;std::getline(std::cin,line);
        while(std::getline(std::cin,line)){
            if(line.rfind("observe ",0)==0){
                try{observe_pool(pool,line.substr(8));}
                catch(const std::runtime_error& e){
                    if(std::string(e.what())!="Native belief: capacity")throw;
                    if(stratified==2){
                        auto indices=threat_sample(pool.states,retained,side,rng);
                        if(fb_retain(&pool,indices.data(),indices.size()))throw std::runtime_error(pool.error);
                    }else if(stratified){
                        auto chosen=king_sample(pool.states,retained,side,rng,[](size_t){return true;});
                        std::vector<size_t> indices;for(auto s:chosen)indices.push_back(s.index);
                        if(fb_retain(&pool,indices.data(),indices.size()))throw std::runtime_error(pool.error);
                    }else retain(pool,retained,rng);
                    approximate=true;reductions++;observe_pool(pool,line.substr(8));
                }
            }else if(line.rfind("move ",0)==0)move_pool(pool,line.substr(5));
            else if(line.rfind("coverage ",0)==0){
                State truth=from_fen(line.substr(9));
                Metrics m;m.set("positions",pool.states.size());m.set("reductions",reductions);
                m.flag("containsTrueState",std::find(pool.states.begin(),pool.states.end(),truth)!=pool.states.end());
                std::cout<<m.json()<<std::endl;
            }
            else if(line.rfind("audit ",0)==0){
                std::istringstream in(line.substr(6));std::string selected,fen;in>>selected;std::getline(in,fen);
                State truth=from_fen(fen);auto list=actions(pool.states.at(0));Vec loss(list.size());
                bool contains=false;std::array<bool,64> kings{};
                for(auto& state:pool.states){
                    contains|=state==truth;U king=state.pieces[5]&state.colors[!side];
                    if(king)kings[__builtin_ctzll(king)]=true;
                    for(size_t a=0;a<list.size();a++){
                        State child=::apply(state,list[a]);U own=child.pieces[5]&child.colors[side];
                        loss[a]+=!own||attacked(child,__builtin_ctzll(own),!side);
                    }
                }
                Metrics m,risks;
                for(size_t a=0;a<list.size();a++)risks.set(uci(list[a]),loss[a]/pool.states.size());
                m.fields["immediateLossFractions"]=risks.json();m.text("selectedMove",selected);
                m.flag("containsTrueState",contains);m.flag("approximate",approximate);
                m.set("reductions",reductions);m.set("positions",pool.states.size());
                m.set("enemyKingLocations",std::count(kings.begin(),kings.end(),true));
                Metrics comparisons;
                for(bool stratify:{false,true}){
                    double absolute_error=0.,coverage=0.;size_t n=std::min(size_t(256),pool.states.size());
                    for(uint64_t trial=1;trial<=32;trial++){
                        RNG random(trial);std::vector<SampledState> sample;
                        if(stratify)sample=king_sample(pool.states,n,side,random,[](size_t){return true;});
                        else for(auto i:sample_indices(pool.states.size(),n,random))sample.push_back({i,1.});
                        Vec estimated(list.size());std::array<bool,64> seen{};
                        for(auto item:sample){
                            const auto& s=pool.states[item.index];U king=s.pieces[5]&s.colors[!side];
                            if(king)seen[__builtin_ctzll(king)]=true;
                            for(size_t a=0;a<list.size();a++){
                                auto child=::apply(s,list[a]);U own=child.pieces[5]&child.colors[side];
                                estimated[a]+=item.mass*(!own||attacked(child,__builtin_ctzll(own),!side))/n;
                            }
                        }
                        for(size_t a=0;a<list.size();a++)
                            absolute_error+=std::abs(estimated[a]-loss[a]/pool.states.size())/(32*list.size());
                        coverage+=double(std::count(seen.begin(),seen.end(),true))/(32*std::count(kings.begin(),kings.end(),true));
                    }
                    Metrics stats;stats.set("meanAbsoluteLossFractionError",absolute_error);
                    stats.set("meanEnemyKingLocationCoverage",coverage);
                    stats.set("sampleSize",n);stats.set("repeats",32);
                    comparisons.fields[stratify?"king":"uniform"]=stats.json();
                }
                m.fields["samplingComparison"]=comparisons.json();
                std::cout<<m.json()<<std::endl;
            }else if(!line.empty())throw std::runtime_error("Unknown belief audit command");
        }return 0;
    }
    if(kind=="evaluate"){
        Evaluator eval(engine);std::string fen;
        if(options&&!options->fog_model.empty())eval.load_fog_model(options->fog_model,options->fog_blend);
        while(std::getline(std::cin,fen)){
            State s=from_fen(fen);auto list=actions(s);std::vector<State> children;
            for(auto m:list)children.push_back(::apply(s,m));
            auto values=eval.children(s,list,children);Metrics result,scores;
            for(size_t i=0;i<list.size();i++)scores.set(uci(list[i]),values[i]);
            result.fields["values"]=scores.json();result.set("calls",eval.calls);result.set("castles",eval.castle_fallbacks);
            auto t=terminal(s);result.fields["terminal"]=t?number(*t):"null";
            std::cout<<result.json()<<std::endl;
        }return 0;
    }
    if(kind=="fallback"){
        int side;U rights;std::string previous,current;
        while(std::cin>>side>>rights>>previous>>current){
            Fallback fallback(side,1);fallback.rights=rights;fallback.previous=previous=="-"?"":previous;fallback.current=current;
            auto scores=fallback.scores();Metrics result;
            for(auto& [move,v]:scores)result.set(uci(move),v);
            std::cout<<result.json()<<std::endl;
        }return 0;
    }
    if(kind=="cfr"){
        // Shared-information trees supplied by the independent Python test.
        size_t ni,nn,nr;int passes;std::cin>>ni>>nn>>nr>>passes;
        std::vector<std::shared_ptr<Info>> infos;
        for(size_t i=0;i<ni;i++){
            int side;size_t n;std::cin>>side>>n;
            auto info=std::make_shared<Info>(Identity{side,i},std::vector<Move>(n));
            for(auto& p:info->rm.strategy)std::cin>>p;infos.push_back(std::move(info));
        }
        std::vector<NodePtr> nodes;
        for(size_t i=0;i<nn;i++){
            int info;double utility;size_t n;std::cin>>info>>utility>>n;
            auto node=std::make_shared<Node>();node->value=utility;
            if(info>=0)node->info=infos.at(size_t(info));
            for(size_t j=0;j<n;j++){size_t child;std::cin>>child;node->children.push_back(nodes.at(child));}
            nodes.push_back(std::move(node));
        }
        WeightedRoots roots;
        for(size_t i=0;i<nr;i++){size_t n;double p;std::cin>>n>>p;roots.emplace_back(nodes.at(n),p);}
        if(!std::cin)throw std::runtime_error("Invalid CFR fixture");
        for(int i=0;i<passes;i++){cfr_pass(roots,true,true);cfr_pass(roots,false,true);}
        double v=0;for(auto& [node,p]:roots)v+=p*value(node);
        std::string result="{\"value\":"+number(v)+",\"infos\":[";
        for(size_t i=0;i<infos.size();i++){
            if(i)result+=",";
            auto& info=*infos[i];Metrics m;
            m.fields["strategy"]=array_json(info.rm.strategy);m.fields["q"]=array_json(info.rm.q);
            m.fields["cf"]=array_json(info.cf_values);m.fields["utilities"]=array_json(info.utilities);
            m.set("updates",info.rm.updates);result+=m.json();
        }
        std::cout<<result<<"]}"<<std::endl;return 0;
    }
    if(kind=="replay"){
        // Force recorded own actions after a decision, so both implementations
        // see the same private history in the performance comparison.
        int side,rounds;size_t worlds;uint64_t seed;
        std::cin>>side>>rounds>>worlds>>seed;
        Options opt;opt.engine=engine;opt.rounds=rounds;opt.worlds=worlds;opt.seed=seed;opt.parallel=false;
        Agent agent(side,opt);
        std::string command,text;std::getline(std::cin,text);
        while(std::getline(std::cin,text)){
            if(text.rfind("observe ",0)==0)agent.observe(text.substr(8));
            else if(text.rfind("move ",0)==0)agent.record_move(parse_move(text.substr(5)));
            else if(text=="solve"){
                double start=now();auto move=agent.choose(180.);
                agent.last_metrics.text("move",uci(move));agent.last_metrics.set("decisionSeconds",now()-start);
                std::cout<<agent.last_metrics.json()<<std::endl;
            }else if(!text.empty())throw std::runtime_error("Unknown replay command");
        }return 0;
    }
    throw std::runtime_error("Unknown probe");
}
}

int main(int argc,char** argv) {
    std::signal(SIGPIPE,SIG_IGN);initialize();
    try {
        Options options;
        options.engine=(std::filesystem::absolute(argv[0]).parent_path()/"stockfish14").string();
        std::string diagnostic;
        auto integer=[](const std::string& v){
            size_t used=0;long long n=std::stoll(v,&used);
            if(used!=v.size()||n<0)throw std::runtime_error("Expected nonnegative integer");return n;
        };
        for(int i=1;i<argc;i++){
            std::string flag=argv[i];
            auto arg=[&](){if(++i>=argc)throw std::runtime_error("Missing value for "+flag);return std::string(argv[i]);};
            if(flag=="--mode"){
                auto mode=arg();if(mode!="reference"&&mode!="research")throw std::runtime_error("Mode must be reference or research");
                options.adaptive=mode=="research";
            }
            else if(flag=="--deep-reserve")options.deep_reserve=true;
            else if(flag=="--paper-v2")options.paper_v2=true;
            else if(flag=="--seconds")options.seconds=std::stod(arg());
            else if(flag=="--worlds")options.worlds=size_t(integer(arg()));
            else if(flag=="--capacity")options.capacity=size_t(integer(arg()));
            else if(flag=="--overflow-sample")options.overflow_sample=size_t(integer(arg()));
            else if(flag=="--seed")options.seed=uint64_t(integer(arg()));
            else if(flag=="--rounds"){options.rounds=int(integer(arg()));if(options.rounds<1)throw std::runtime_error("rounds must be positive");}
            else if(flag=="--retained-worlds")options.retained=size_t(integer(arg()));
            else if(flag=="--recovery-checkpoints")options.recovery_checkpoints=int(integer(arg()));
            else if(flag=="--king-roots")options.king_roots=true;
            else if(flag=="--king-retention")options.king_retention=true;
            else if(flag=="--risk-guard")options.risk_guard=std::stod(arg());
            else if(flag=="--queen-probe-opening")options.queen_probe_opening=true;
            else if(flag=="--opening-d4")options.opening_d4=true;
            else if(flag=="--opening-black-mix")options.opening_black_mix=true;
            else if(flag=="--opponent-model")options.opponent_model=true;
            else if(flag=="--model-uniform"){options.opponent_model=true;options.model_uniform=true;}
            else if(flag=="--threat-retention")options.threat_retention=true;
            else if(flag=="--threat-search")options.threat_search=true;
            else if(flag=="--fog-model")options.fog_model=arg();
            else if(flag=="--fog-blend")options.fog_blend=std::stod(arg());
            else if(flag=="--continuations")options.continuations=true;
            else if(flag=="--continuation-risk-cap"){options.continuations=true;options.continuation_risk_cap=std::stod(arg());}
            else if(flag=="--serial")options.parallel=false;
            else if(flag=="--diagnostics")options.diagnostics=true;
            else if(flag=="--metrics")options.metrics=arg();
            else if(flag=="--engine")options.engine=arg();
            else if(flag=="--probe")diagnostic=arg();
            else if(flag=="--backend"){if(arg()!="native")throw std::runtime_error("C++ executable only supports native backend");}
            else if(flag=="--help"){
                std::cout<<"Native Obscuro reconstruction\n"
                    <<"--mode reference|research [--paper-v2] --seconds 1 --worlds 256 --capacity 1000000\n"
                    <<"Reference overflow: --overflow-sample N (disabled by default)\n"
                    <<"--seed 1 --serial --rounds N --engine PATH --metrics PATH --diagnostics\n"
                    <<"Research: --retained-worlds 4096 --recovery-checkpoints 0|1|2\n"
                    <<"Experimental: --king-roots --king-retention --risk-guard FRACTION --queen-probe-opening\n"
                    <<"Arena opening experiments: --opening-d4 --opening-black-mix (first move only)\n"
                    <<"Knowledge experiments: --opponent-model --model-uniform --threat-retention --continuations\n"
                    <<"Continuation safety: --continuation-risk-cap FRACTION\n"
                    <<"Search/value experiments: --threat-search --fog-model PATH --fog-blend 0.15\n";return 0;
            }else throw std::runtime_error("Unknown option "+flag);
        }
        if(!std::isfinite(options.seconds)||options.seconds<=0||!options.worlds||!options.capacity||!options.retained||
           options.recovery_checkpoints<0||options.recovery_checkpoints>2||
           !std::isfinite(options.risk_guard)||options.risk_guard>1||options.risk_guard< -1||
           !std::isfinite(options.continuation_risk_cap)||options.continuation_risk_cap>1||options.continuation_risk_cap< -1||
           !std::isfinite(options.fog_blend)||options.fog_blend<0||options.fog_blend>.25)
            throw std::runtime_error("Invalid budget or count");
        if(options.deep_reserve && (!options.paper_v2||options.adaptive||!options.overflow_sample))throw std::runtime_error("--deep-reserve requires sampled paper reference");
        if(options.paper_v2&&options.adaptive)throw std::runtime_error("--paper-v2 requires reference mode");
        if(options.overflow_sample && (options.adaptive||options.overflow_sample>options.capacity))
            throw std::runtime_error("--overflow-sample requires reference mode and a count at most capacity");
        if(options.queen_probe_opening&&options.opening_d4)
            throw std::runtime_error("Conflicting White opening experiments");
        if(!diagnostic.empty())return probe(diagnostic,options.engine,&options);
        std::string line;if(!std::getline(std::cin,line)||line!="fow")return 0;
        if(!std::getline(std::cin,line))throw std::runtime_error("Missing protocol header");
        std::istringstream header(line);std::string side;double base,increment;
        if(!(header>>side>>base>>increment)||(side!="w"&&side!="b")||!std::isfinite(base)||!std::isfinite(increment)||base<=0||increment<0)
            throw std::runtime_error("Invalid protocol header");
        Agent agent(side=="w",options);agent.increment=increment;
        std::ofstream metrics;
        if(!options.metrics.empty()){metrics.open(options.metrics,std::ios::app);if(!metrics)throw std::runtime_error("Cannot open metrics");}
        std::cout<<"ready"<<std::endl;
        while(std::getline(std::cin,line)){
            if(!line.empty()&&line.back()=='\r')line.pop_back();
            if(line.size()==64&&line.find_first_not_of("?-PNBRQKpnbrqk")==std::string::npos){agent.observe(line);continue;}
            size_t used=0;double remaining;
            try{remaining=std::stod(line,&used);}catch(const std::exception&){continue;}
            if(used!=line.size()||!std::isfinite(remaining)||remaining<0)continue;
            Move move=agent.choose(remaining);agent.record_move(move);
            agent.last_metrics.text("move",uci(move));
            if(options.diagnostics)std::cerr<<agent.last_metrics.json()<<std::endl;
            if(metrics)metrics<<agent.last_metrics.json()<<std::endl;
            std::cout<<"move "<<uci(move)<<std::endl;
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<"obscuro: "<<e.what()<<std::endl;return 1;}
}
