// Offline diagnostic. Input is private observations and our own recorded moves.
// Uses frozen v3 types without modifying the tested candidate or its artifacts.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(int argc,char** argv){initialize();try{
    if(argc!=2)throw std::runtime_error("Expected engine");
    int side;std::cin>>side;std::string line;std::getline(std::cin,line);
    CompactKnowledge k(side);Fallback f(side,1);Evaluator evaluator(argv[1]);
    while(std::getline(std::cin,line)){
        if(line.rfind("observe ",0)==0){k.observe(line.substr(8));f.observe(line.substr(8));}
        else if(line.rfind("move ",0)==0){auto m=parse_move(line.substr(5));k.record(m,f);f.record(m);}
        else if(line.rfind("analyze ",0)==0){
            RNG rng(std::stoul(line.substr(8)));double start=now(),deadline=start+1.;
            CompactScenarios scenarios(k,f,rng,start+.2);scenarios.generate();
            auto legal=scenarios.legal;auto partial=candidates(f.current,side,f.rights,f.previous).first;
            Vec sums(legal.size()),worst(legal.size(),1.);std::vector<int> risk(legal.size());
            std::vector<bool> safe;int safe_count=0,ordinary=0,stress=0;
            for(auto m:legal){safe.push_back(k.threats(::apply(partial,m),m).empty());safe_count+=safe.back();}
            std::string boards="[";bool first=true,interrupted=false;
            std::vector<std::pair<const State*,bool>> queue;
            for(size_t i=0;i<std::max(scenarios.ordinary.size(),scenarios.stress.size());i++){
                if(i<scenarios.ordinary.size())queue.emplace_back(&scenarios.ordinary[i],false);
                if(i<scenarios.stress.size())queue.emplace_back(&scenarios.stress[i],true);
            }
            for(auto [state,is_stress]:queue){try{
                check_time(deadline);std::vector<State> children;for(auto m:legal)children.push_back(::apply(*state,m));
                evaluator.timeout=std::max(.001,deadline-now());auto values=evaluator.children(*state,legal,children,deadline);
                check_time(deadline);if(is_stress)stress++;else ordinary++;
                for(size_t i=0;i<legal.size();i++){
                    double v=values[i]*(side?1.:-1.);worst[i]=std::min(worst[i],v);if(!is_stress)sums[i]+=v;
                    auto t=terminal(children[i]);risk[i]+=t&&*t*(side?1.:-1.)<0;
                }
                Metrics board;board.text("fen",to_fen(*state));board.flag("stress",is_stress);
                if(!first)boards+=",";first=false;boards+=board.json();
            }catch(const Deadline&){interrupted=true;break;}}
            Metrics row,actions_;std::string masks="[",lo="[",hi="[";auto low=k.low(),high=k.high();
            for(int i=0;i<6;i++){if(i){masks+=",";lo+=",";hi+=",";}masks+=quote(std::to_string(k.possible[i]));lo+=std::to_string(low[i]);hi+=std::to_string(high[i]);}
            row.fields["possible"]=masks+"]";row.fields["low"]=lo+"]";row.fields["high"]=hi+"]";
            row.fields["boards"]=boards+"]";row.set("ply",k.plies);row.set("ordinary",ordinary);row.set("stress",stress);
            row.set("safeCount",safe_count);row.set("promotionsPossible",k.promotions);row.text("required",std::to_string(k.required));
            row.set("total",k.total);row.flag("interrupted",interrupted);row.set("seconds",now()-start);
            size_t best=legal.size();double bestv=-infinity;
            for(size_t i=0;i<legal.size();i++){
                Metrics action;action.flag("certifiedSafe",safe[i]);action.set("sampledTerminalLosses",risk[i]);
                if(ordinary){double mean=sums[i]/ordinary,score=.8*mean+.2*worst[i];
                    action.set("mean",mean);action.set("worst",worst[i]);action.set("score",score);
                    if((!safe_count||safe[i])&&(best==legal.size()||score>bestv)){best=i;bestv=score;}}
                actions_.fields[uci(legal[i])]=action.json();
            }
            if(best<legal.size())row.text("diagnosticChoice",uci(legal[best]));
            row.fields["actions"]=actions_.json();std::cout<<row.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Unknown private event");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
