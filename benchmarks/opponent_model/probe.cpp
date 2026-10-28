// Inference mode receives only one player's observations and actual own moves.
// It emits hypothesis fingerprints; truth is joined afterward in Python.
#include "belief.cpp"
#include "adaptive.hpp"
#include "unique_sampler.hpp"
using namespace obscuro;
uint64_t state_fingerprint(const State& s) {
    uint64_t h=14695981039346656037ULL;
    for(unsigned char c:to_fen(s)){h^=c;h*=1099511628211ULL;}
    return h;
}
std::string fingerprint(const State& s) {
    std::ostringstream o;o<<std::hex<<state_fingerprint(s);return o.str();
}
struct Arm {std::map<std::string,int> counts;double unique=0,seconds=0;};
int main(int argc,char** argv){initialize();try{
    if(argc>1&&std::string(argv[1])=="fingerprint") {
        Pool initial(true,1);std::cout<<fingerprint(initial.states[0])<<std::endl;return 0;
    }
    // A separate invocation for scoring the fixed predictor on labels. No
    // inference state or sampler is created or shared with this mode.
    if(argc>1&&std::string(argv[1])=="policy") {
        std::string line;
        while(std::getline(std::cin,line)) {
            auto split=line.find(' ');auto target=line.substr(0,split);auto board=from_fen(line.substr(split+1));
            auto list=actions(board);auto p=opponent_policy(board,list);double hit=0.,brier=0.;
            for(size_t i=0;i<list.size();i++){bool label=uci(list[i])==target;if(label)hit=p[i];brier+=(p[i]-label)*(p[i]-label);}
            if(hit<=0)throw std::runtime_error("Recorded opponent move not legal");
            Metrics m;m.set("probability",hit);m.set("uniform",1./list.size());m.set("brier",brier);m.set("uniformBrier",1.-1./list.size());
            std::cout<<m.json()<<std::endl;
        }
        return 0;
    }
    int side;uint64_t seed;size_t capacity,retained,worlds;int trials;
    std::cin>>side>>seed>>capacity>>retained>>worlds>>trials;
    Pool pool(side,capacity);RNG reductions(seed);ModeledBelief weighted(side,seed+1),uniform(side,seed+1);
    uniform.use_policy=false;bool valid=true;int reduction_count=0,observations=0,queries=0;
    std::string line,error;std::getline(std::cin,line);
    while(std::getline(std::cin,line)) {
        if(line.rfind("observe ",0)==0) {
            auto view=line.substr(8);observations++;
            // Fixed-work diagnostic: preserve the existing filter's256particle
            // rule but allow completion. Timings are measured, not turn budgets.
            weighted.observe(view);uniform.observe(view);
            if(valid)try{observe_pool(pool,view);}catch(const std::runtime_error& e){
                if(std::string(e.what())=="Native belief: capacity") {
                    retain(pool,retained,reductions);reduction_count++;
                    try{observe_pool(pool,view);}catch(const std::runtime_error& x){
                        error=x.what();if(error!="Native belief: empty"&&error!="Native belief: capacity")throw;
                        valid=false;
                    }
                }else if(std::string(e.what())=="Native belief: empty"){valid=false;error=e.what();}
                else throw;
            }
            // No restoration of the main pool: keep all sampler arms on the
            // same support. Invalid auxiliary filters restart only from it.
            if(valid){if(!weighted.valid)weighted.seed_from(pool);if(!uniform.valid)uniform.seed_from(pool);}
        }else if(line.rfind("move ",0)==0) {
            auto m=parse_move(line.substr(5));weighted.move(m);uniform.move(m);
            if(valid)move_pool(pool,uci(m));
        }else if(line.rfind("query ",0)==0) {
            int ply=std::stoi(line.substr(6));queries++;Metrics row;
            row.set("ply",ply);row.flag("valid",valid);row.text("error",error);row.set("states",valid?pool.states.size():0);
            row.set("reductions",reduction_count);row.set("weightedResets",weighted.resets);row.set("uniformResets",uniform.resets);
            row.set("weightedFilterSeconds",weighted.seconds);row.set("uniformFilterSeconds",uniform.seconds);
            row.set("weightedStates",weighted.weights.size());row.set("uniformStates",uniform.weights.size());
            row.set("observations",observations);
            for(auto name:{"weighted","uniform"}) {
                const auto& weights=std::string(name)=="weighted"?weighted.weights:uniform.weights;
                Metrics p;double ss=0.;for(auto& [s,w]:weights){p.set(fingerprint(s),w);ss+=w*w;}
                row.fields[std::string(name)+"Posterior"]=p.json();row.set(std::string(name)+"ESS",ss>0?1./ss:0.);
            }
            if(valid) {
                // Write hypothesis membership before any truth label is joined.
                // Little-endian64 fingerprints avoid emitting megabytes of JSON.
                if(argc!=3||std::string(argv[1])!="--support-dir")throw std::runtime_error("Support output directory required");
                std::ofstream support(std::string(argv[2])+"/support-"+std::to_string(ply)+".bin",std::ios::binary);
                for(auto& state:pool.states){uint64_t h=state_fingerprint(state);for(int byte=0;byte<8;byte++)support.put(char((h>>(8*byte))&255));}
                support.close();if(!support)throw std::runtime_error("Support audit output failed");
                size_t count=std::min(worlds,pool.states.size());std::array<Arm,4> arms;
                for(int repeat=0;repeat<trials;repeat++)for(int mode=0;mode<4;mode++) {
                    RNG random(seed+1000003ULL*queries+7919ULL*repeat);double start=now();std::vector<SampledState> sample;
                    if(mode==0)for(auto i:sample_indices(pool.states.size(),count,random))sample.push_back({i,1.});
                    if(mode==1)sample=model_sample(pool.states,count,weighted.weights,random,[](size_t){return true;},infinity);
                    if(mode==2)sample=model_unique_sample(pool.states,count,weighted.weights,random,[](size_t){return true;},infinity);
                    if(mode==3)sample=model_unique_sample(pool.states,count,uniform.weights,random,[](size_t){return true;},infinity);
                    arms[mode].seconds+=now()-start;arms[mode].unique+=sample.size();
                    std::unordered_set<size_t> used;
                    for(auto s:sample){if(!used.insert(s.index).second)throw std::runtime_error("Duplicate emitted root");arms[mode].counts[fingerprint(pool.states[s.index])]++;}
                    if(mode!=1&&sample.size()!=count)throw std::runtime_error("Distinct breadth invariant failed");
                }
                row.set("requested",count);
                const char* names[]={"baseline","legacy","uniqueWeighted","uniqueUniform"};
                for(int mode=0;mode<4;mode++) {
                    Metrics arm,hits;for(auto& [k,n]:arms[mode].counts)hits.set(k,n);
                    arm.fields["hits"]=hits.json();arm.set("meanDistinct",arms[mode].unique/trials);
                    arm.set("meanSeconds",arms[mode].seconds/trials);row.fields[names[mode]]=arm.json();
                }
            }
            std::cout<<row.json()<<std::endl;
        }else if(!line.empty())throw std::runtime_error("Unknown private command");
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
