// Exact scalar bridge potential. Frozen expansion ABI stays available unchanged.
#include "native_kernel_v2.cpp"

struct HpcCount {
    char placement[96];
    uint64_t rights;
    int ep, turn, count;
};

HpcCount hpc_key(const State& s,const std::vector<Move>& legal) {
    HpcCount key{};auto f=to_fen(s);auto placement=f.substr(0,f.find(' '));
    placement.erase(std::remove(placement.begin(),placement.end(),'~'),placement.end());
    copy_string(placement,key.placement,sizeof key.placement);
    key.rights=s.rights;key.turn=s.turn;key.ep=-1;key.count=1;
    for(auto m:legal) if(s.kind(m.from)==0 && m.to==s.ep &&
        !(s.occupied()&bit(m.to)) && m.from%8!=m.to%8)key.ep=s.ep;
    return key;
}

bool hpc_equal(const HpcCount& a,const HpcCount& b) {
    return a.rights==b.rights && a.ep==b.ep && a.turn==b.turn &&
        std::strcmp(a.placement,b.placement)==0;
}

bool hpc_terminal(const State& s,const std::vector<Move>& legal,
        const HpcCount* counts,size_t n,const std::vector<HpcCount>& extra) {
    U king=s.pieces[5]&s.colors[!s.turn];
    if(!king || attacked(s,__builtin_ctzll(king),s.turn) || s.halfmove>=100 || legal.empty())return true;
    auto key=hpc_key(s,legal);int count=0;
    for(size_t i=0;i<n;++i)if(hpc_equal(key,counts[i]))count+=counts[i].count;
    for(auto& k:extra)if(hpc_equal(key,k))count+=k.count;
    return count>=3;
}

std::vector<Move> hpc_legal(const State& s) {
    auto legal=hpn_legal(s);
    if(legal.size()>512)throw std::runtime_error("Native history child capacity exceeded");
    return legal;
}

extern "C" size_t hpc_count_size() {return sizeof(HpcCount);}

// observations contains only the next <=3 already observed private entries.
// remaining is the full number of transcript plies left, not a window endpoint.
extern "C" double hpc_likelihood(const char* fen,int side,int remaining,int live,
        const char* first_own,const char* follow_own,const char* observations,
        const HpcCount* counts,size_t n,char* error,size_t error_size) {
    try {
        initialize();if(remaining<1)throw std::runtime_error("Empty bridge window");
        State s=hpn_from_fen(fen);auto legal=hpc_legal(s);
        std::vector<HpcCount> extra;int offset=0;
        auto valid=[&](const State& b,const std::vector<Move>& moves,int ply,
                       const std::vector<HpcCount>& additions) {
            if(hpn_observation(b,side)!=std::string(observations+64*(ply-1),64))return false;
            return (ply==remaining && !live) || !hpc_terminal(b,moves,counts,n,additions);
        };
        if(s.turn==bool(side)) {
            if(hpc_terminal(s,legal,counts,n,extra))return 0.;
            auto it=std::find_if(legal.begin(),legal.end(),[&](Move m){return uci(m)==first_own;});
            if(it==legal.end())return 0.;
            s=hpn_apply(s,*it);legal=hpc_legal(s);extra.push_back(hpc_key(s,legal));++offset;
            if(!valid(s,legal,offset,extra))return 0.;
            if(offset==remaining)return 1.;
        }
        if(hpc_terminal(s,legal,counts,n,extra))return 0.;
        int compatible=0;bool follow=offset+2<=remaining;
        for(auto move:legal) {
            State child=hpn_apply(s,move);auto child_moves=hpc_legal(child);
            extra.push_back(hpc_key(child,child_moves));
            bool ok=valid(child,child_moves,offset+1,extra);
            if(ok && follow) {
                auto it=std::find_if(child_moves.begin(),child_moves.end(),[&](Move m){return uci(m)==follow_own;});
                if(it==child_moves.end())ok=false;
                else {
                    State next=hpn_apply(child,*it);auto next_moves=hpc_legal(next);
                    extra.push_back(hpc_key(next,next_moves));
                    ok=valid(next,next_moves,offset+2,extra);extra.pop_back();
                }
            }
            extra.pop_back();compatible+=ok;
        }
        // The prior is uniform over ALL legal hidden actions, before filtering.
        return double(compatible)/legal.size();
    } catch(const std::exception& e) {
        if(error_size){std::strncpy(error,e.what(),error_size-1);error[error_size-1]=0;}
        return -1.;
    }
}
