#include <iostream>
#include <iomanip>
#include <sys/resource.h>

static uint64_t digest(const std::vector<State>& states){
    uint64_t h=1;
    for(const auto& s:states) h=(h*1099511628211ULL)^Hash{}(s);
    return h;
}
int main(int argc,char** argv){
    if(argc!=4) return 2;
    initialize();
    const bool parallel=std::string(argv[1])=="two";
    Pool pool(std::string(argv[2])=="white",4000000);
    pool.overflow_sample=262144; pool.spare_limit=262144; pool.overflow_seed=std::stoull(argv[3]);
    std::string line;
    while(std::getline(std::cin,line)){
        const auto before=pool.states.size();
        const bool own=line.rfind("move ",0)==0;
        const bool enemy=!own && pool.started && !pool.pending;
        const auto start=Clock::now();
        const int rc=own ? fb_move(&pool,line.c_str()+5)
                         : (parallel?parallel_observe:fb_observe)(&pool,line.c_str(),0.);
        const double elapsed=std::chrono::duration<double>(Clock::now()-start).count();
        if(rc) throw std::runtime_error(pool.error);
        struct rusage usage{};
        if(getrusage(RUSAGE_SELF,&usage)) return 3;
        std::cout<<std::setprecision(15)<<elapsed<<' '<<usage.ru_maxrss<<' '<<int(own)<<' '<<int(enemy)
                 <<' '<<before<<' '<<pool.states.size()<<' '<<digest(pool.states)<<' '<<pool.spare_boards.size()
                 <<' '<<digest(pool.spare_boards)<<' '<<pool.overflow_updates<<' '<<pool.generated<<'\n';
    }
}
