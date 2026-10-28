// Reconstruct from genuine private observations/own actions. No referee truth.
// Search is omitted: these sampled pools are not asserted to be historical pools.
#include "belief.cpp"
#include "adaptive.hpp"
#include "policy.hpp"
using namespace obscuro;
bool same(const Pool& a,const Pool& b){
    if(a.started!=b.started||a.pending!=b.pending||a.side!=b.side||a.capacity!=b.capacity||a.states.size()!=b.states.size())return false;
    std::unordered_set<State,Hash> states(a.states.begin(),a.states.end());
    for(auto& s:b.states)if(!states.count(s))return false;return true;
}
std::string fingerprint(const Pool& p){
    std::vector<U> hashes;for(auto& s:p.states)hashes.push_back(Hash{}(s));std::sort(hashes.begin(),hashes.end());
    U h=1469598103934665603ULL;for(U x:hashes){h^=x;h*=1099511628211ULL;}
    h^=U(p.started)|(U(p.pending)<<1)|(U(p.side)<<2);return std::to_string(h);
}
struct Trial { Pool output; Metrics metrics; bool ok; };
Trial attempt(const Pool& input,const std::string& view,double budget){
    Pool output=input;double start=now();int code=fb_observe(&output,view.c_str(),budget);double elapsed=now()-start;
    Metrics m;m.set("budget",budget);m.set("elapsed",elapsed);m.flag("success",code==0);
    m.text("error",output.error);m.set("states",output.states.size());m.set("generated",output.generated);
    m.text("inputFingerprint",fingerprint(input));m.text("outputFingerprint",fingerprint(output));
    bool unchanged=input.states==output.states&&input.started==output.started&&input.pending==output.pending&&input.side==output.side&&input.capacity==output.capacity;
    m.flag("failedTransactionPreserved",code==0||unchanged);
    if(code && !unchanged)throw std::runtime_error("Failed retry changed ordered states/phase");
    return {std::move(output),m,code==0};
}
int main(){
    initialize();try{
        int side,order;uint64_t seed;std::cin>>side>>seed>>order;
        Pool pool(side,1000000);RNG sampling(seed^0x9e3779b97f4a7c15ULL);
        double clock;int count,decision=0,reductions=0;
        while(std::cin>>clock>>count){
            double turn=2.+clock/35.,deadline=now()+.35*turn;
            std::vector<std::string> views(count);for(auto& view:views)std::cin>>view;
            for(auto& view:views){
                try{observe_pool(pool,view,std::max(.001,deadline-now()));}
                catch(const std::runtime_error& error){
                    std::string reason=error.what();
                    if(reason=="Native belief: empty"){
                        Metrics m;m.text("status","prefix_empty");m.set("decision",decision);std::cout<<m.json()<<'\n';return 0;
                    }
                    if(!dynamic_cast<const Deadline*>(&error)&&reason!="Native belief: capacity")throw;
                    retain(pool,4096,sampling);reductions++;
                    // Find the first legacy retry deadline along this frozen history.
                    auto locator=attempt(pool,view,.05);
                    if(locator.ok){pool=std::move(locator.output);continue;}
                    if(locator.output.error!="deadline"){
                        Metrics m;m.text("status","retry_"+locator.output.error);m.set("decision",decision);std::cout<<m.json()<<'\n';return 0;
                    }
                    std::vector<Trial> trials;std::vector<bool> extended;
                    for(int repeat=0;repeat<3;repeat++)for(int j=0;j<2;j++){
                        bool longer=(order+repeat+j)%2;
                        trials.push_back(attempt(pool,view,longer?.5:.05));extended.push_back(longer);
                        trials.back().metrics.set("repeat",repeat);trials.back().metrics.flag("extended",longer);
                    }
                    auto oracle=attempt(pool,view,5.);
                    bool short_deadlines=true,rescued=true,valid=oracle.ok,parity=true,timing=true,dominance=false;
                    std::string rows="[";
                    for(size_t i=0;i<trials.size();i++){
                        auto& t=trials[i];bool matches=t.ok&&oracle.ok&&same(t.output,oracle.output);
                        t.metrics.flag("matchesIndependentEnumeration",matches);
                        if(t.ok&&!matches)parity=false;
                        if(extended[i]){rescued&=matches;timing&=std::stod(t.metrics.fields.at("elapsed"))<=.75;}
                        else short_deadlines&=!t.ok&&t.output.error=="deadline";
                        if(i)rows+=",";rows+=t.metrics.json();
                    }
                    for(size_t i=0;i<trials.size();i+=2){
                        auto& short_trial=trials[extended[i]?i+1:i];auto& long_trial=trials[extended[i]?i:i+1];
                        dominance|=short_trial.ok&&!long_trial.ok;
                    }
                    Metrics m;m.text("status","compared");m.set("decision",decision);m.set("reductions",reductions);
                    m.set("inputStates",pool.states.size());m.text("inputFingerprint",fingerprint(pool));
                    m.flag("shortDeadlineAllThree",short_deadlines);m.flag("rescuedAllThree",rescued);
                    m.flag("oracleValid",valid);m.flag("successfulEnumerationParity",parity);m.flag("extendedTimingClean",timing);
                    m.flag("dominanceViolation",dominance);
                    m.fields["trials"]=rows+"]";m.fields["locator"]=locator.metrics.json();m.fields["oracle"]=oracle.metrics.json();
                    std::cout<<m.json()<<'\n';return 0;
                }
            }
            std::string move;std::cin>>move;if(move!="end")move_pool(pool,move);decision++;
        }
        Metrics m;m.text("status","no_retry_deadline_reproduced");m.set("decisions",decision);std::cout<<m.json()<<'\n';
    }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
}
