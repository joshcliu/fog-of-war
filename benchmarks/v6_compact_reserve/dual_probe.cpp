#define main frozen_cold_diagnostic_entry
#include "cold_contract.cpp"
#undef main

int main(int argc,char** argv) {
    try {
        if(argc!=5)throw std::runtime_error("mode, side, seed, allowance required");
        initialize();
        const bool dual=std::string(argv[1])=="dual";
        const bool side=std::string(argv[2])=="white";
        Probe probe(side,std::stoull(argv[3]),4000000,262144,491520,true);
        probe.pool.dual_bank=dual;
        probe.reserve.sibling_mode=true;
        U checksum=0;
        for(std::string line;std::getline(std::cin,line);) {
            if(line=="begin")continue;
            if(line=="turn"){if(probe.empty)throw std::runtime_error("early depletion");++probe.turns;continue;}
            if(line!="last"){
                if(probe.op(line)){
                    auto& a=probe.reserve.anchor;
                    for(const auto& b:probe.pool.states)checksum=checksum*31+Hash{}(b);
                    for(size_t i=0;i<a.root_count();++i)checksum=checksum*31+Hash{}(a.root_at(i));
                }
                continue;
            }
            if(!probe.empty || !probe.reserve.commits)throw std::runtime_error("case did not reproduce");
            auto& r=probe.reserve;
            const bool ok=r.restore(probe.pool,10.*std::stod(argv[4]));
            auto bytes=dual ? r.anchor.compact.bytes()+r.previous.value().compact.bytes() :
                              r.anchor.cold.capacity()*sizeof(PackedBoard);
            std::cout << "{\"generations\":" << r.commits << ",\"digest\":" << checksum
                      << ",\"seconds\":" << number(r.last_seconds) << ",\"shots\":" << r.prior_calls
                      << ",\"additional\":" << r.prior_success << ",\"payload\":" << bytes
                      << ",\"ownTurn\":" << probe.turns+1 << ",\"fens\":[";
            if(ok)for(size_t i=0;i<probe.pool.states.size();++i){
                if(i)std::cout << ',';
                std::cout << '"' << to_fen(probe.pool.states[i]) << '"';
            }
            std::cout << "]}" << std::endl;
            return 0;
        }
        throw std::runtime_error("missing endpoint");
    } catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
