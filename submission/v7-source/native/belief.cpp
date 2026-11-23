// Original FoW rules implementation. Differentially checked against the MIT referee.
// No Stockfish source is used here. A C ABI keeps enumeration out of Python's GIL.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <exception>
#include <iterator>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_set>
#include <vector>

using U = uint64_t;
using Clock = std::chrono::steady_clock;
constexpr const char* symbols = "pnbrqk";
U bit(int s) { return U(1) << s; }
int pop(U& mask) { int s = __builtin_ctzll(mask); mask &= mask - 1; return s; }
struct Move { int from, to, promotion = -1; };
struct State {
    std::array<U,6> pieces{};
    std::array<U,2> colors{};
    U promoted=0, rights=0;
    int halfmove=0, fullmove=1, ep=-1;
    bool turn=true;
    bool operator==(const State& b) const {
        return pieces==b.pieces && colors==b.colors && promoted==b.promoted && rights==b.rights &&
               halfmove==b.halfmove && fullmove==b.fullmove && ep==b.ep && turn==b.turn;
    }
    U occupied() const { return colors[0] | colors[1]; }
    int kind(int s) const { for(int p=0;p<6;p++) if(pieces[p]&bit(s)) return p; return -1; }
    void erase(int s) {
        U keep=~bit(s); for(auto& p:pieces) p&=keep;
        for(auto& c:colors) c&=keep; promoted&=keep;
    }
    void put(int s,int p,bool side,bool promote=false) {
        pieces[p]|=bit(s);colors[side]|=bit(s);if(promote)promoted|=bit(s);
    }
};
struct Hash {
    size_t operator()(const State& s) const {
        U h=0x9e3779b97f4a7c15ULL;
        auto mix=[&](U x) { x^=x>>30;x*=0xbf58476d1ce4e5b9ULL;x^=x>>27;
            x*=0x94d049bb133111ebULL;x^=x>>31;h^=x+0x9e3779b97f4a7c15ULL+(h<<6)+(h>>2); };
        for(U x:s.pieces)mix(x);for(U x:s.colors)mix(x);mix(s.promoted);mix(s.rights);
        mix(U(s.halfmove)|(U(s.fullmove)<<16)|(U(s.ep+1)<<40)|(U(s.turn)<<48));return h;
    }
};
U knights[64], kings[64], pawns[2][64];
void initialize() {
    static bool done=false;if(done)return;done=true;
    for(int s=0;s<64;s++) {
        int f=s%8,r=s/8;
        for(int df=-2;df<=2;df++)for(int dr=-2;dr<=2;dr++) {
            int x=f+df,y=r+dr;if(x<0||x>7||y<0||y>7)continue;
            if(std::abs(df)*std::abs(dr)==2)knights[s]|=bit(y*8+x);
            if(std::max(std::abs(df),std::abs(dr))==1)kings[s]|=bit(y*8+x);
            if(std::abs(df)==1 && std::abs(dr)==1)pawns[dr>0][s]|=bit(y*8+x);
        }
    }
}
U slides(int square,U occupied,bool diagonal,bool straight) {
    U result=0;
    constexpr int dirs[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
    for(int d=0;d<8;d++) {
        if((d<4&&!straight)||(d>=4&&!diagonal))continue;
        int f=square%8,r=square/8;
        while(true) { f+=dirs[d][0];r+=dirs[d][1];if(f<0||f>7||r<0||r>7)break;
            int to=r*8+f;result|=bit(to);if(occupied&bit(to))break; }
    }
    return result;
}
bool attacked(const State& s,int square,bool side) {
    U own=s.colors[side];
    if(pawns[!side][square]&s.pieces[0]&own)return true;
    if(knights[square]&s.pieces[1]&own)return true;
    if(kings[square]&s.pieces[5]&own)return true;
    if(slides(square,s.occupied(),true,false)&(s.pieces[2]|s.pieces[4])&own)return true;
    return slides(square,s.occupied(),false,true)&(s.pieces[3]|s.pieces[4])&own;
}
bool survived(const State& s,bool mover) {
    U k=s.pieces[5]&s.colors[mover];
    return k && (s.pieces[5]&s.colors[!mover]) && !attacked(s,__builtin_ctzll(k),!mover);
}

template<class Emit> void moves(const State& s,bool side,Emit emit) {
    U own=s.colors[side], enemy=s.colors[!side], occupied=own|enemy;
    for(int p=1;p<6;p++) {
        U pieces=s.pieces[p]&own;
        while(pieces) { int from=pop(pieces);
            U targets=p==1?knights[from]:p==5?kings[from]:slides(from,occupied,p!=3,p!=2);
            targets&=~own;while(targets)emit(Move{from,pop(targets)});
        }
    }
    U pp=s.pieces[0]&own;
    while(pp) {
        int from=pop(pp),rank=from/8,step=side?8:-8,to=from+step;
        auto pawnMove=[&](int target) {
            if(target/8==(side?7:0))for(int p=1;p<=4;p++)emit(Move{from,target,p});
            else emit(Move{from,target});
        };
        U captures=pawns[side][from]&enemy;
        while(captures)pawnMove(pop(captures));
        if(to>=0&&to<64&&!(occupied&bit(to))) {
            pawnMove(to);
            if(rank==(side?1:6)&&!(occupied&bit(to+step)))emit(Move{from,to+step});
        }
        if(side==s.turn && s.ep>=0 && !(occupied&bit(s.ep)) &&
           rank==(side?4:3) && (pawns[side][from]&bit(s.ep)))emit(Move{from,s.ep});
    }
    int home=side?0:56,king=home+4;
    if(!(s.pieces[5]&own&bit(king)) || (s.promoted&bit(king)))return;
    if(s.rights&bit(home+7) && s.pieces[3]&own&bit(home+7) && !(s.promoted&bit(home+7)) &&
       !(occupied&(bit(home+5)|bit(home+6))))emit(Move{king,home+6});
    if(s.rights&bit(home) && s.pieces[3]&own&bit(home) && !(s.promoted&bit(home)) &&
       !(occupied&(bit(home+1)|bit(home+2)|bit(home+3))))emit(Move{king,home+2});
}
State apply(const State& before,Move m) {
    State s=before;int p=s.kind(m.from);bool side=s.turn;
    if(p<0 || !(s.colors[side]&bit(m.from)))throw std::runtime_error("Invalid move origin");
    bool promotion=s.promoted&bit(m.from),capture=s.occupied()&bit(m.to);
    s.halfmove=(p==0||capture)?0:s.halfmove+1;
    s.fullmove+=!side;s.ep=-1;
    s.rights&=~(bit(m.from)|bit(m.to));
    if(p==5 && !promotion)s.rights&=~(side?U(255):(U(255)<<56));
    s.erase(m.from);s.erase(m.to);
    if(p==0 && m.to==before.ep && !capture && m.from%8!=m.to%8)s.erase(m.to+(side?-8:8));
    if(p==0 && std::abs(m.to-m.from)==16)s.ep=(m.from+m.to)/2;
    if(p==5 && std::abs(m.to-m.from)==2) {
        int rook=(side?0:56)+(m.to>m.from?7:0),target=(m.to+m.from)/2;
        s.erase(rook);s.put(target,3,side);
    }
    s.put(m.to,m.promotion>=0?m.promotion:p,side,promotion||m.promotion>=0);
    s.turn=!side;return s;
}
U visible(const State& s,bool side) {
    U result=s.colors[side];
    moves(s,side,[&](Move m) {
        result|=bit(m.to);
        if((s.pieces[0]&bit(m.from)) && m.to==s.ep && !(s.occupied()&bit(m.to)) &&
            m.from%8!=m.to%8)result|=bit(m.to+(side?-8:8));
    });return result;
}
std::string observation(const State& s,bool side) {
    U mask=visible(s,side);std::string out(64,'?');
    for(int i=0;i<64;i++)if(mask&bit(i)) {
        int p=s.kind(i);out[i]=p<0?'-':symbols[p];
        if(p>=0&&(s.colors[1]&bit(i)))out[i]=char(out[i]-'a'+'A');
    }return out;
}
struct Evidence {
    U known=0,occupied=0,ours=0;
    std::array<U,6> pieces{};std::array<U,2> colors{};bool side;
    Evidence(const std::string& view,bool side):side(side) {
        if(view.size()!=64)throw std::runtime_error("Observation must have 64 squares");
        for(int i=0;i<64;i++) {
            char c=view[i];if(c=='?')continue;known|=bit(i);if(c=='-')continue;
            bool color=c>='A'&&c<='Z';char lower=color?char(c-'A'+'a'):c;
            auto p=std::strchr(symbols,lower);if(!p)throw std::runtime_error("Invalid observation piece");
            pieces[p-symbols]|=bit(i);colors[color]|=bit(i);occupied|=bit(i);
        }ours=colors[side];
    }
    bool matches(const State& s) const {
        if((s.occupied()&known)!=occupied || s.colors[side]!=ours || (s.colors[!side]&known)!=colors[!side])return false;
        for(int p=0;p<6;p++)if((s.pieces[p]&known)!=pieces[p])return false;
        return visible(s,side)==known;
    }
};
State from_fen(const std::string& fen) {
    State s;std::string placement,turn,rights,ep;std::istringstream in(fen);
    if(!(in>>placement>>turn>>rights>>ep>>s.halfmove>>s.fullmove))throw std::runtime_error("Invalid FEN");
    int rank=7,file=0,last=-1;
    for(char c:placement) {
        if(c=='/'){rank--;file=0;continue;}if(c>='1'&&c<='8'){file+=c-'0';continue;}
        if(c=='~'){if(last<0)throw std::runtime_error("Invalid promoted marker");s.promoted|=bit(last);continue;}
        bool side=c>='A'&&c<='Z';char lower=side?char(c-'A'+'a'):c;
        const char* p=std::strchr(symbols,lower);
        if(!p||rank<0||file>7)throw std::runtime_error("Invalid FEN board");
        last=rank*8+file++;s.put(last,int(p-symbols),side);
    }
    if(rank!=0||file!=8)throw std::runtime_error("Incomplete FEN board");
    s.turn=turn=="w";
    for(char c:rights) {if(c=='K')s.rights|=bit(7);if(c=='Q')s.rights|=bit(0);if(c=='k')s.rights|=bit(63);if(c=='q')s.rights|=bit(56);}
    if(ep!="-") {if(ep.size()!=2||ep[0]<'a'||ep[0]>'h'||ep[1]<'1'||ep[1]>'8')throw std::runtime_error("Invalid FEN ep");s.ep=(ep[1]-'1')*8+ep[0]-'a';}
    // Match clean_castling_rights for standard (non-Chess960) boards.
    for(bool side:{false,true}) {
        int home=side?0:56;
        if(!(s.pieces[5]&s.colors[side]&bit(home+4)) || s.promoted&bit(home+4))s.rights&=~(U(255)<<home);
    }
    s.rights&=s.pieces[3]&~s.promoted;
    return s;
}
std::string to_fen(const State& s) {
    std::ostringstream out;
    for(int r=7;r>=0;r--) {
        int empty=0;
        for(int f=0;f<8;f++) {int q=r*8+f,p=s.kind(q);if(p<0){empty++;continue;}
            if(empty){out<<empty;empty=0;}char c=symbols[p];if(s.colors[1]&bit(q))c=char(c-'a'+'A');
            out<<c;if(s.promoted&bit(q))out<<'~';
        }if(empty)out<<empty;if(r)out<<'/';
    }
    out<<(s.turn?" w ":" b ");std::string rights;
    for(auto pair:{std::pair<int,char>{7,'K'},{0,'Q'},{63,'k'},{56,'q'}})if(s.rights&bit(pair.first))rights+=pair.second;
    out<<(rights.empty()?"-":rights)<<' ';
    if(s.ep<0)out<<'-';else out<<char('a'+s.ep%8)<<char('1'+s.ep/8);
    out<<' '<<s.halfmove<<' '<<s.fullmove;return out.str();
}
Move parse_move(const std::string& text) {
    if(text.size()!=4&&text.size()!=5)throw std::runtime_error("Invalid move length");
    for(int i:{0,2})if(text[i]<'a'||text[i]>'h'||text[i+1]<'1'||text[i+1]>'8')throw std::runtime_error("Invalid move square");
    Move m{(text[1]-'1')*8+text[0]-'a',(text[3]-'1')*8+text[2]-'a'};
    if(text.size()==5) {const char* p=std::strchr(symbols,text[4]);if(!p||p-symbols<1||p-symbols>4)throw std::runtime_error("Invalid promotion");m.promotion=int(p-symbols);}
    return m;
}
std::string uci(Move m) {
    std::string out;out+=char('a'+m.from%8);out+=char('1'+m.from/8);out+=char('a'+m.to%8);out+=char('1'+m.to/8);
    if(m.promotion>=0)out+=symbols[m.promotion];return out;
}
// Bottom-k over distinct compatible positions. A transposition gets the same
// priority every time it appears in this update, regardless of its move history.
struct RankedBoard {
    U priority;
    State board;
    bool operator<(const RankedBoard& other) const {
        if(priority!=other.priority)return priority<other.priority;
        const auto key=[](const State& s){
            return std::tie(s.pieces,s.colors,s.promoted,s.rights,s.halfmove,s.fullmove,s.ep,s.turn);
        };
        return key(board)<key(other.board);
    }
};
struct CompatibleSample {
    size_t limit;
    U salt;
    std::set<RankedBoard> kept;
    void offer(const State& board) {
        U h=U(Hash{}(board))^salt;
        h=(h^(h>>30))*0xbf58476d1ce4e5b9ULL;
        h=(h^(h>>27))*0x94d049bb133111ebULL;
        RankedBoard entry{h^(h>>31),board};
        if(kept.size()==limit && !(entry<*kept.rbegin()))return;
        if(kept.insert(entry).second && kept.size()>limit)kept.erase(std::prev(kept.end()));
    }
};
struct Pool {
    bool side,started=false,pending=false;size_t capacity;std::vector<State> states;
    std::string error;uint64_t generated=0;
    size_t overflow_sample=0,spare_limit=0;
    std::vector<State> spare_boards;
    U overflow_seed=0,overflow_updates=0;
    Pool(bool side,size_t capacity):side(side),capacity(capacity) {
        states.push_back(from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"));
    }
};
void copy_string(const std::string& s,char* out,size_t size) {
    if(s.size()+1>size)throw std::runtime_error("Output buffer too small");std::memcpy(out,s.c_str(),s.size()+1);
}
extern "C" {
void* fb_new(int side,size_t capacity) {initialize();try{return new Pool(side!=0,capacity);}catch(...){return nullptr;}}
// Research checkpoints preserve protocol phase as well as positions. Sampling
// directly from a checkpoint avoids copying its entire vector on every retry.
void* fb_clone(void* p,const size_t* indices,size_t count) {
    auto& pool=*static_cast<Pool*>(p);
    try {
        auto next=new Pool(pool.side,pool.capacity);
        try {
            next->started=pool.started;next->pending=pool.pending;
            next->overflow_sample=pool.overflow_sample;next->overflow_seed=pool.overflow_seed;
            next->overflow_updates=pool.overflow_updates;
            next->states.clear();
            if(indices) {
                next->states.reserve(count);
                for(size_t i=0;i<count;i++)next->states.push_back(pool.states.at(indices[i]));
                if(next->states.empty())throw std::runtime_error("Cannot clone zero states");
            } else next->states=pool.states;
        } catch(...) {delete next;throw;}
        return next;
    } catch(const std::exception& e){pool.error=e.what();return nullptr;}
}
void fb_delete(void* p) {delete static_cast<Pool*>(p);}
const char* fb_error(void* p) {return static_cast<Pool*>(p)->error.c_str();}
size_t fb_count(void* p) {return static_cast<Pool*>(p)->states.size();}
uint64_t fb_generated(void* p) {return static_cast<Pool*>(p)->generated;}
int fb_get(void* p,size_t index,char* out,size_t size) {
    auto& pool=*static_cast<Pool*>(p);try {copy_string(to_fen(pool.states.at(index)),out,size);return 0;}
    catch(const std::exception& e){pool.error=e.what();return -1;}
}
int fb_reset(void* p,const char* fen) {
    auto& pool=*static_cast<Pool*>(p);try {pool.states={from_fen(fen)};pool.started=false;pool.pending=false;pool.overflow_updates=0;return 0;}
    catch(const std::exception& e){pool.error=e.what();return -1;}
}
int fb_observe(void* p,const char* view,double seconds) {
    auto& pool=*static_cast<Pool*>(p);
    try {
        Evidence evidence(view,pool.side);bool enemy=pool.started&&!pool.pending;
        std::unordered_set<State,Hash> next;next.reserve(std::min(pool.capacity,pool.states.size()*2));
        CompatibleSample sample{pool.overflow_sample+pool.spare_limit,pool.overflow_seed+pool.overflow_updates*0x9e3779b97f4a7c15ULL,{}};
        bool sampling=false;
        auto start=Clock::now();pool.generated=0;
        auto add=[&](const State& child,bool check,bool mover) {
            if((++pool.generated&4095)==0 && seconds>0 && std::chrono::duration<double>(Clock::now()-start).count()>seconds)
                throw std::runtime_error("deadline");
            if(child.halfmove>=100 || (check&&!survived(child,mover)) || !evidence.matches(child))return;
            if(sampling){sample.offer(child);return;}
            next.insert(child);
            if(next.size()>pool.capacity){
                if(!pool.overflow_sample)throw std::runtime_error("capacity");
                for(const auto& state:next)sample.offer(state);
                decltype(next){}.swap(next);
                sampling=true;
            }
        };
        for(const auto& s:pool.states) {
            if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});
            else add(s,pool.pending,pool.side);
        }
        std::vector<State> committed;
        if(sampling){
            committed.reserve(std::min(pool.overflow_sample,sample.kept.size()));
            std::vector<State> extra;
            extra.reserve(sample.kept.size()-std::min(pool.overflow_sample,sample.kept.size()));
            for(const auto& entry:sample.kept){
                if(committed.size()<pool.overflow_sample)committed.push_back(entry.board);
                else extra.push_back(entry.board);
            }
            if(pool.spare_limit)pool.spare_boards.swap(extra);
        }else{
            if(next.empty())throw std::runtime_error("empty");
            committed.reserve(next.size());for(const auto& s:next)committed.push_back(s);
        }
        if(sampling)++pool.overflow_updates;
        pool.states.swap(committed);pool.started=true;pool.pending=false;pool.error.clear();return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
int fb_move(void* p,const char* text) {
    auto& pool=*static_cast<Pool*>(p);
    try {
        Move m=parse_move(text);std::unordered_set<State,Hash> next;next.reserve(pool.states.size());
        for(const auto& s:pool.states) {
            bool legal=false;moves(s,s.turn,[&](Move a){legal|=a.from==m.from&&a.to==m.to&&a.promotion==m.promotion;});
            if(!legal)throw std::runtime_error("Inconsistent action set");next.insert(apply(s,m));
        }
        pool.states.assign(next.begin(),next.end());pool.pending=true;return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
// Rules oracle endpoint: input FEN -> both observations, moves and successor FENs.
int fb_inspect(void* p,const char* fen,char* out,size_t size) {
    auto& pool=*static_cast<Pool*>(p);
    try {auto s=from_fen(fen);std::string result=observation(s,true)+'\n'+observation(s,false)+'\n';
        moves(s,s.turn,[&](Move m){result+=uci(m)+'\t'+to_fen(apply(s,m))+'\n';});
        copy_string(result,out,size);return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
// Search expansion: all legal moves and both resulting private observations.
// Pure rules computation, no solver state or hidden truth from the referee.
int fb_expand(void* p,const char* fen,char* out,size_t size) {
    auto& pool=*static_cast<Pool*>(p);
    try {auto s=from_fen(fen);std::string result;
        moves(s,s.turn,[&](Move m){auto child=apply(s,m);
            result+=uci(m)+'\t'+observation(child,true)+'\t'+observation(child,false)+'\n';});
        copy_string(result,out,size);return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
// Explicit research-only approximation; never called by the strict reference.
int fb_retain(void* p,const size_t* indices,size_t count) {
    auto& pool=*static_cast<Pool*>(p);
    try {std::vector<State> next;next.reserve(count);
        for(size_t i=0;i<count;i++)next.push_back(pool.states.at(indices[i]));
        if(next.empty())throw std::runtime_error("Cannot retain zero states");
        pool.states.swap(next);return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
}
