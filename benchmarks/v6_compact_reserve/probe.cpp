// Compiled immediately after the native filter plus a lab-only packed variant.
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sys/resource.h>
#include <unordered_map>

double seconds_since(Clock::time_point t){return std::chrono::duration<double>(Clock::now()-t).count();}
size_t peak_rss(){
    rusage r{};
    if(getrusage(RUSAGE_SELF,&r))throw std::runtime_error("getrusage");
#ifdef __APPLE__
    return size_t(r.ru_maxrss);
#else
    return size_t(r.ru_maxrss)*1024;
#endif
}
void write_board(std::ostream& out,const State& s){
    out.write(reinterpret_cast<const char*>(s.pieces.data()),48);
    out.write(reinterpret_cast<const char*>(s.colors.data()),16);
    for(const auto& x:{s.promoted,s.rights})out.write(reinterpret_cast<const char*>(&x),8);
    for(const auto& x:{s.halfmove,s.fullmove,s.ep})out.write(reinterpret_cast<const char*>(&x),4);
    out.put(s.turn?1:0);
}

void check_codec(const State& board){
    if(!(PackedBoard(board).board()==board))throw std::runtime_error("lossy cold board");
}

void fixtures(){
    size_t n=0;
    for(const auto& fen:{
       "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
       "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 51 614",
       "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 96 1198",
       "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 153",
       "4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 19",
       "1r2k3/P7/8/3q~4/8/8/8/4K3 w - - 0 27",
       "4k3/8/8/8/4B~3/8/p7/1R2K3 b - - 0 106"}){
        auto s=from_fen(fen);check_codec(s);++n;
        moves(s,s.turn,[&](Move m){
            auto child=apply(s,m);check_codec(child);++n;
            PackedRank a{11,PackedBoard(s)},b{11,PackedBoard(child)};
            if((a<b)!=(RankedBoard{11,s}<RankedBoard{11,child}) || a<a)
                throw std::runtime_error("rank mismatch on forced collision");
        });
    }
    std::cout<<"{\"testedStates\":"<<n<<",\"stateBytes\":"<<sizeof(State)<<",\"packedBytes\":"<<sizeof(PackedBoard)<<"}\n";
}

// Recover the first generating parent of every ranked native spare. Charge the full
// second pass, index and scratch. Once built, the two rank-indexed arrays preserve
// random access and the existing recovery cursor order.
void parent_audit(const Pool& p,const std::vector<State>& parents){
    const auto& spare=p.spare_boards;
    auto start=Clock::now();
    const uint32_t missing=std::numeric_limits<uint32_t>::max();
    std::unordered_map<State,uint32_t,Hash> wanted;
    wanted.reserve(spare.size());for(size_t i=0;i<spare.size();++i)wanted.emplace(spare[i],i);
    std::vector<uint32_t> index(spare.size(),missing);
    std::vector<uint16_t> encoded(spare.size());
    std::vector<State> kept;
    size_t repeated=0,single=0,unique_hits=0;
    for(const auto& parent:parents){
        size_t assigned=0;
        moves(parent,parent.turn,[&](Move m){
            State next=apply(parent,m);
            const auto it=wanted.find(next);if(it==wanted.end())return;
            auto i=it->second;
            if(index[i]!=missing){++repeated;return;}
            index[i]=kept.size();
            encoded[i]=uint16_t(m.from | (m.to<<6) | ((m.promotion+1)<<12));
            ++assigned;
        });
        if(assigned){kept.push_back(parent);unique_hits+=assigned;single+=assigned==1;}
    }
    if(unique_hits!=spare.size() || wanted.size()!=spare.size())throw std::runtime_error("missing or repeated ranked spare");
    double build=seconds_since(start);
    start=Clock::now();
    for(size_t i=0;i<index.size();++i){
        auto m=encoded[i];State s=apply(kept.at(index[i]),{m&63,(m>>6)&63,int(m>>12)-1});
        if(!(s==spare[i]))throw std::runtime_error("parent roundtrip");
    }
    auto bytes=sizeof(State)*kept.size()+index.size()*sizeof(index[0])+encoded.size()*sizeof(encoded[0]);
    std::cout<<"{\"kind\":\"parents\",\"allParents\":"<<parents.size()<<",\"referencedParents\":"<<kept.size()
        <<",\"singletonParents\":"<<single<<",\"reserve\":"<<spare.size()<<",\"otherGeneratingPaths\":"<<repeated
        <<",\"tightPayloadBytes\":"<<bytes<<",\"allocatedVectorBytes\":"<<kept.capacity()*sizeof(State)+index.capacity()*4+encoded.capacity()*2
        <<",\"secondPassSeconds\":"<<build<<",\"validateSeconds\":"<<seconds_since(start)<<",\"diagnosticPeakRss\":"<<peak_rss()<<"}\n";
}

int main(int argc,char** argv){
  try{
    initialize();std::cout<<std::setprecision(14);
    if(argc==2 && std::string(argv[1])=="fixtures"){fixtures();return 0;}
    if(argc!=7)throw std::runtime_error("mode side salt cap spare export required");
    std::string mode=argv[1];bool packed=mode=="packed";
    if(!packed && mode!="flat" && mode!="parents")throw std::runtime_error("bad mode");
    Pool p(std::string(argv[2])=="white",std::stoull(argv[4]));
    p.overflow_seed=std::stoull(argv[3]);p.spare_limit=std::stoull(argv[5]);p.overflow_sample=std::min<size_t>(262144,p.capacity);
    std::vector<State> parents;
    if(mode=="parents")saved_parents=&parents;
    int updates=0;
    for(std::string line;std::getline(std::cin,line);){
        if(line.rfind("move ",0)==0){
            if(fb_move(&p,line.c_str()+5))throw std::runtime_error(p.error);continue;
        }
        if(line.size()!=64)throw std::runtime_error("invalid private observation");
        const bool enemy=p.started && !p.pending;
        size_t parent_count=p.states.size();auto t=Clock::now();
        int rc=packed?packed_observe(&p,line.c_str(),0):fb_observe(&p,line.c_str(),0);
        auto elapsed=seconds_since(t);++updates;
        if(rc)throw std::runtime_error(p.error);
        if(!p.overflow_updates)continue;
        auto rss=peak_rss();
        if(!enemy || p.states.size()!=p.overflow_sample)throw std::runtime_error("unexpected first overflow");
        size_t n=packed?cold.size():p.spare_boards.size();
        if(n!=p.spare_limit)throw std::runtime_error("incomplete spare");
        if(mode=="parents")parent_audit(p,parents);
        std::ofstream raw(argv[6],std::ios::binary);
        for(const auto& s:p.states){check_codec(s);write_board(raw,s);}
        for(size_t i=0;i<n;++i){
            if(packed)write_board(raw,cold[i].board());
            else{check_codec(p.spare_boards[i]);write_board(raw,p.spare_boards[i]);}
        }
        raw.close();if(!raw)throw std::runtime_error("storage failure");
        std::cout<<"{\"kind\":\"overflow\",\"updates\":"<<updates<<",\"parents\":"<<parent_count<<",\"generated\":"<<p.generated
                <<",\"active\":"<<p.states.size()<<",\"spare\":"<<n<<",\"seconds\":"<<elapsed<<",\"peakRss\":"<<rss
                <<",\"anchorBytes\":"<<(packed?cold.capacity()*sizeof(PackedBoard):p.spare_boards.capacity()*sizeof(State))<<"}\n";
        return 0;
    }
    throw std::runtime_error("assigned prefix ended without overflow");
  }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
