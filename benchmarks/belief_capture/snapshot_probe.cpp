// Reuse the unchanged prior trial checks; only the input acquisition differs.
#define main reconstructed_history_main
#include "../belief_retry/retry_probe.cpp"
#undef main
#include "snapshot.hpp"
int main(int argc,char** argv) {
    initialize();try {
        if(argc!=3)throw std::runtime_error("Expected pool file and order");
        std::ifstream input(argv[1]);auto [pool,view]=read_pool(input);int order=std::stoi(argv[2]);
        std::vector<Trial> trials;std::vector<bool> extended;
        for(int repeat=0;repeat<3;repeat++)for(int j=0;j<2;j++) {
            bool longer=(order+repeat+j)%2;
            trials.push_back(attempt(pool,view,longer?.5:.05));extended.push_back(longer);
            trials.back().metrics.set("repeat",repeat);trials.back().metrics.flag("extended",longer);
        }
        auto oracle=attempt(pool,view,5.);
        bool short_deadlines=true,rescued=true,parity=true,timing=true,dominance=false;
        std::string rows="[";
        for(size_t i=0;i<trials.size();i++) {
            auto& t=trials[i];bool matches=t.ok&&oracle.ok&&same(t.output,oracle.output);
            t.metrics.flag("matchesIndependentEnumeration",matches);
            if(t.ok&&!matches)parity=false;
            if(extended[i]){rescued&=matches;timing&=std::stod(t.metrics.fields.at("elapsed"))<=.75;}
            else short_deadlines&=!t.ok&&t.output.error=="deadline";
            if(i)rows+=",";rows+=t.metrics.json();
        }
        for(size_t i=0;i<trials.size();i+=2) {
            auto& shorter=trials[extended[i]?i+1:i];auto& longer=trials[extended[i]?i:i+1];
            dominance|=shorter.ok&&!longer.ok;
        }
        Metrics m;m.text("status","compared");m.text("inputFingerprint",fingerprint(pool));
        m.set("inputStates",pool.states.size());m.flag("shortDeadlineAllThree",short_deadlines);
        m.flag("rescuedAllThree",rescued);m.flag("oracleValid",oracle.ok);
        m.flag("successfulEnumerationParity",parity);m.flag("extendedTimingClean",timing);
        m.flag("dominanceViolation",dominance);m.fields["trials"]=rows+"]";
        m.fields["oracle"]=oracle.metrics.json();std::cout<<m.json()<<'\n';
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
