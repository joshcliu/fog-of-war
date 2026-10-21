// Offline direct inference timing; never linked into the playing bot.
#include "../native/belief.cpp"
#include "../native/fog_evaluator.hpp"
#include <iostream>
#include <iomanip>

int main(int argc,char** argv) {
    try {
        if(argc!=2)throw std::runtime_error("Usage: fog_value_microbench MODEL");
        initialize();auto model=obscuro::FogValueModel::load(argv[1],.15);
        auto control=model;control.blend=0.;
        std::vector<std::pair<State,double>> input;std::string line;
        while(std::getline(std::cin,line)) {
            size_t at=line.find('\t');if(at==std::string::npos)throw std::runtime_error("Expected FEN, tab, score");
            input.emplace_back(from_fen(line.substr(0,at)),std::stod(line.substr(at+1)));
        }
        if(input.empty())throw std::runtime_error("No benchmark positions");
        constexpr int repeats=1000;std::array<std::vector<double>,2> times;
        volatile double checksum=0.;
        for(int trial=0;trial<6;trial++)for(int second=0;second<2;second++) {
            int which=(trial+second)%2;const auto& evaluator=which?model:control;
            auto start=Clock::now();
            for(int r=0;r<repeats;r++)for(const auto& item:input)checksum+=evaluator.predict(item.first,item.second);
            double us=std::chrono::duration<double>(Clock::now()-start).count()*1e6/(repeats*input.size());
            if(trial)times[which].push_back(us); // First cycle warms instruction/data caches.
        }
        std::sort(times[0].begin(),times[0].end());std::sort(times[1].begin(),times[1].end());
        std::cout<<std::setprecision(17)<<"{\"positions\":"<<input.size()<<",\"callsPerRun\":"<<input.size()*repeats
                 <<",\"runsPerMode\":5,\"rawMicroseconds\":"<<times[0][2]
                 <<",\"fogMicroseconds\":"<<times[1][2]<<",\"extraMicroseconds\":"<<times[1][2]-times[0][2]
                 <<",\"checksum\":"<<checksum<<"}\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
