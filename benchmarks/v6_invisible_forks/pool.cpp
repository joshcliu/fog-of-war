// Offline native V6 belief enumeration. Queries contain private inputs only.
#include "belief.cpp"
#include "runtime.hpp"
namespace obscuro {
#include "deep.hpp"
#include "reserve.hpp"
}

void describe(const State& state, bool verify) {
    const bool side=state.turn;
    std::string placement(64,'0');
    for(int square=0;square<64;++square)
        if(state.colors[!side]&bit(square))
            placement[side?square:square^56]=char('1'+state.kind(square));
    std::cout<<"B "<<placement<<" ";
    moves(state,side,[&](Move own){
        const auto next=apply(state,own);
        U king=next.colors[side]&next.pieces[5];
        if(!king || !(next.colors[!side]&next.pieces[5]))return;
        int target=__builtin_ctzll(king);
        if(attacked(next,target,!side))
            moves(next,!side,[&](Move reply){
                if(reply.to==target)std::cout<<uci(own)<<"."<<uci(reply)<<",";
            });
    });
    std::cout<<"|";
    if(verify)std::cout<<to_fen(state);
    std::cout<<'\n';
}

int main(int argc,char** argv){
    if(argc!=3)return 2;
    initialize();
    bool side=std::string(argv[1])=="white";
    uint64_t seed=std::stoull(argv[2]);
    Pool pool(side,4000000);
    pool.overflow_seed=seed;pool.overflow_sample=262144;pool.spare_limit=262144;
    obscuro::ReserveHistory reserve(side,seed);
    bool live=true;
    std::string cmd,arg;
    while(std::cin>>cmd>>arg){
        if(cmd=="view"){
            reserve.record(false,arg);
            const auto overflow=pool.overflow_updates;
            if(live && fb_observe(&pool,arg.c_str(),0)<0){
                if(pool.error!="empty")throw std::runtime_error(pool.error);
                pool.states.clear();live=false;
            }
            if(pool.overflow_updates>overflow)reserve.snapshot(pool);
        }else if(cmd=="move"){
            reserve.record(true,arg);
            if(live && fb_move(&pool,arg.c_str())<0)throw std::runtime_error(pool.error);
        }else if(cmd=="turn"){
            if(!live && !reserve.anchor.states.empty())live=reserve.restore(pool,std::stod(arg));
        }else if(cmd=="query"){
            uint64_t salt; std::cin>>salt;
            std::mt19937_64 rng(salt);
            size_t n=pool.states.size(),k=std::min(n,size_t(512));
            std::set<size_t> indices;
            for(size_t j=n-k;j<n;++j){
                size_t pick=std::uniform_int_distribution<size_t>(0,j)(rng);
                if(!indices.insert(pick).second)indices.insert(j);
            }
            std::cout<<"Q "<<arg<<" "<<n<<" "<<k<<" "<<pool.overflow_updates<<" "<<reserve.successes<<'\n';
            bool first=true;
            for(auto i:indices){describe(pool.states[i],first); first=false;}
        }else return 3;
    }
}
