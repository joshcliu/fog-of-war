#include "belief.cpp"
#include "likelihood.hpp"
#include <iostream>
#include <iomanip>

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    initialize();
    const auto policy=fog_likelihood::load_policy(argv[1]);
    std::cout<<std::setprecision(17);
    std::string key;
    while (std::getline(std::cin,key)) {
        for (bool full:{false,true}) {
            auto start=Clock::now();
            auto result=fog_likelihood::infer(policy,key,full);
            double elapsed=std::chrono::duration<double>(Clock::now()-start).count();
            std::cout<<result.boards.size()<<" "<<result.paths<<" "<<result.fullHits
                     <<" "<<result.viewHits<<" "<<elapsed<<"\n";
            for (const auto& entry:result.boards) std::cout<<entry.first<<"\t"<<entry.second<<"\n";
        }
        std::cout.flush();
    }
}

