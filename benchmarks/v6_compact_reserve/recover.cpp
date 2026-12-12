// Exercise the actual compiled Pool, ReserveHistory and DeepFirst cursor.
#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;

struct Probe {
    Pool pool;
    ReserveHistory reserve;
    bool empty=false;
    size_t turns=0;
    Probe(bool side,U seed,size_t cap,size_t width,size_t cold_width,bool packed):pool(side,cap),reserve(side,seed) {
        pool.overflow_seed=seed;pool.overflow_sample=width;pool.spare_limit=cold_width;pool.packed_updates=packed;
    }
    bool op(const std::string& line){
        if(line.rfind("move ",0)==0){
            const auto move=line.substr(5);
            if(!empty && fb_move(&pool,move.c_str()))throw std::runtime_error(pool.error);
            reserve.record(true,move);
        }else{
            if(line.size()!=64)throw std::runtime_error("bad observation");
            reserve.record(false,line);
            if(empty)return false;
            size_t n=pool.overflow_updates;
            if(fb_observe(&pool,line.c_str(),0.)){
                if(pool.error!="empty")throw std::runtime_error(pool.error);
                empty=true;pool.states.clear();
            }else if(pool.overflow_updates!=n){
                reserve.snapshot(pool);return true;
            }
        }
        return false;
    }
};

void compare(const Probe& a,const Probe& b){
    if(a.empty!=b.empty || a.pool.states!=b.pool.states ||
        a.reserve.anchor.root_count()!=b.reserve.anchor.root_count() || a.reserve.commits!=b.reserve.commits)
        throw std::runtime_error("anchor parity");
    for(size_t i=0;i<a.reserve.anchor.root_count();++i)
        if(!(a.reserve.anchor.root_at(i)==b.reserve.anchor.root_at(i)))throw std::runtime_error("cold order");
}

int main(int argc,char** argv){
  try{
    if(argc!=8)throw std::runtime_error("mode, side, seed, cap, width, spare, bank");
    initialize();bool control=std::string(argv[1])=="control";
    bool packed=std::string(argv[1])=="packed";
    bool side=std::string(argv[2])=="white";
    U seed=std::stoull(argv[3]);size_t cap=std::stoull(argv[4]),width=std::stoull(argv[5]),spare=std::stoull(argv[6]);
    double bank=std::stod(argv[7]);
    Probe live(side,seed,cap,width,spare,packed);
    std::unique_ptr<Probe> copy;
    if(control)copy=std::make_unique<Probe>(side,seed,cap,width,spare,true);
    size_t comparisons=0, restored=0;
    double started=now(),turn_started=started;
    for(std::string line;std::getline(std::cin,line);){
        if(line=="turn"){
            ++live.turns;
            if(live.empty && !control)throw std::runtime_error("unexpected earlier exhaustion");
            continue;
        }
        if(line=="last"){
            if(!live.empty || !live.reserve.anchor.root_count())throw std::runtime_error("historical exhaustion not reached");
            auto snapshot_count=live.reserve.anchor.root_count();
            auto view_ops=live.reserve.queue.size();
            double prefix=now()-started;
            // Both arms got the same observed bank, including the submitted 2s
            // supervisor reserve. Enter recovery with this turn's elapsed time charged.
            double before=now();
            bool found=live.reserve.restore(live.pool,std::max(0.,bank-std::min(2.,bank*.25)-(before-turn_started)));
            std::cout<<"{\"firstEmptyDecision\":"<<live.turns+1<<",\"completed\":"<<(found?"true":"false")
                     <<",\"recoverySeconds\":"<<number(now()-before)<<",\"verifiedEndpoints\":"<<(found?live.pool.states.size():0)
                     <<",\"rootsVisited\":"<<live.reserve.cursor.roots_seen<<",\"anchor\":"<<snapshot_count
                     <<",\"snapshots\":"<<live.reserve.commits<<",\"opsSinceSnapshot\":"<<view_ops
                     <<",\"historySeconds\":"<<number(prefix)<<",\"focalBank\":"<<number(bank)
                     <<",\"focalUpdateSeconds\":"<<number(before-turn_started)<<"}"<<std::endl;
            return 0;
        }
        if(line=="begin"){turn_started=now();continue;}
        bool anchor=live.op(line);
        if(copy){
            if(copy->op(line)!=anchor)throw std::runtime_error("generation mismatch");
            compare(live,*copy);
            auto& a=live.reserve;auto& b=copy->reserve;
            if(a.anchor.root_count()){
                // Independently exercise the same deterministic sequence of bounded
                // resume steps, even on fixture turns where live play would not recover.
                auto x=a.cursor.find(a.anchor,a,infinity,2,16);
                auto y=b.cursor.find(b.anchor,b,infinity,2,16);
                if(x!=y || a.cursor.index!=b.cursor.index || a.cursor.roots_seen!=b.cursor.roots_seen ||
                   a.cursor.rng!=b.cursor.rng)throw std::runtime_error("cursor parity");
                ++comparisons;restored+=x.size();
            }
            if(live.empty)break;
        }
    }
    if(!control)throw std::runtime_error("missing recovery target");
    std::cout<<"{\"cursorComparisons\":"<<comparisons<<",\"endpointsCompared\":"<<restored
             <<",\"generations\":"<<live.reserve.commits<<"}"<<std::endl;
  }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
