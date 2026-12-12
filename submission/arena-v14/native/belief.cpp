// Original FoW rules implementation. Differentially checked against the MIT referee.
// No Stockfish source is used here. A C ABI keeps enumeration out of Python's GIL.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <atomic>
#include <condition_variable>
#include <deque>
#include <exception>
#include <mutex>
#include <random>
#include <thread>
#include <iterator>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <cmath>
#include <cstdio>
#include <functional>
#include <limits>
#include <unordered_map>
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
// Belief repair (see prepare.py). Alters a board so that it fits the evidence; false if it cannot.
inline bool sound(const State& s) {
    U all=0;
    for(int p=0;p<6;p++){if(all&s.pieces[p])return false;all|=s.pieces[p];}
    if((s.colors[0]&s.colors[1])||(s.colors[0]|s.colors[1])!=all)return false;
    for(bool side:{false,true})if(__builtin_popcountll(s.pieces[5]&s.colors[side])!=1)return false;
    return !(s.pieces[0]&0xff000000000000ffULL)&&!(s.promoted&~all)&&s.halfmove<100;
}
template<class Random> bool refit(State& s,const Evidence& evidence,bool side,bool mover,Random& random) {
    const bool enemy=!side;
    U extra=s.colors[side]&~evidence.ours;                       // men of ours that are gone
    while(extra)s.erase(pop(extra));
    if(s.colors[side]!=evidence.ours)return false;               // a man of ours the board never had
    for(int p=0;p<6;p++)if((s.pieces[p]&evidence.ours)!=(evidence.pieces[p]&evidence.ours))return false;
    std::array<int,6> spare{};                                   // enemy men lifted off squares we see
    U lifted=s.colors[enemy]&evidence.known;
    while(lifted){
        int q=pop(lifted),kind=s.kind(q);
        if((evidence.colors[enemy]&bit(q))&&(evidence.pieces[kind]&bit(q)))continue;
        s.erase(q);spare[kind]++;
    }
    U wanted=evidence.colors[enemy]&~s.colors[enemy];
    while(wanted){
        int q=pop(wanted),kind=-1;
        for(int p=0;p<6;p++)if(evidence.pieces[p]&bit(q))kind=p;
        if(kind<0)return false;
        if(spare[kind])spare[kind]--;
        else{
            U sources=s.pieces[kind]&s.colors[enemy]&~evidence.known;
            if(!sources){
                if(kind==5||kind==0)return false;
                if(spare[0])spare[0]--;                          // a pawn that promoted unseen
                else{U pawns_left=s.pieces[0]&s.colors[enemy]&~evidence.known;if(!pawns_left)return false;s.erase(pop(pawns_left));}
            }else{
                int skip=int(random()%unsigned(__builtin_popcountll(sources)));
                while(skip--)sources&=sources-1;
                s.erase(__builtin_ctzll(sources));
            }
        }
        s.put(q,kind,enemy);
    }
    for(int kind=0;kind<6;kind++)while(spare[kind]--){           // displaced men go somewhere unseen
        U open=~evidence.known&~s.occupied();
        if(kind==0)open&=~0xff000000000000ffULL;
        if(!open)return false;
        int skip=int(random()%unsigned(__builtin_popcountll(open)));
        while(skip--)open&=open-1;
        s.put(__builtin_ctzll(open),kind,enemy);
    }
    s.ep=-1;
    for(bool colour:{false,true}){
        int home=colour?0:56;
        if(!(s.pieces[5]&s.colors[colour]&bit(home+4))||(s.promoted&bit(home+4)))s.rights&=~(U(255)<<home);
    }
    s.rights&=s.pieces[3]&~s.promoted;
    // As in the ordinary update: the side that just moved cannot have left its king capturable.
    return sound(s)&&survived(s,mover)&&evidence.matches(s);
}
#include "policy.hpp"
struct Pool {
    bool side,started=false,pending=false;size_t capacity;std::vector<State> states;
    std::string error;uint64_t generated=0;
    size_t overflow_sample=0,spare_limit=0;
    // Faster update (see prepare.py): 0 = as submitted; verify compares with the submitted update.
    size_t threads=0;bool verify=false;uint64_t verified=0;double fast_seconds=0.,plain_seconds=0.;
    bool repair=false;uint64_t repairs=0;
    // Move model (see prepare.py): one weight per board, summing to 1, while a table is loaded.
    std::vector<float> weights;const policy::Table* table=nullptr;float mix=.1f;size_t keep=0;int last_to=-1;
    const policy::Book* book=nullptr;   // opening book blended into the table for the first moves
#define FOW_HISTORY_BELIEF 1
    // History (see prepare.py): per board, the opponent's last four moves on its heaviest way in; with weights
    // loaded, the model adds one for how each move relates to them.
    std::vector<uint64_t> memory;const policy::History* history=nullptr;
#define FOW_HISTORY_SHARE 1
    float history_share=0.f;   // a merged board keeps the memory only if its heaviest way in holds this share of its weight
    uint64_t trims=0,weighted_updates=0,weighted_failures=0;double weighted_seconds=0.;
    // Engine values for the heaviest boards (see prepare.py): one caller per engine process. Each fills the engine's
    // value of every legal move of a board from the mover's side, or returns false to leave the board to the table.
#define FOW_ENGINE_BELIEF 1
    std::vector<std::function<bool(const State&,const std::vector<Move>&,std::vector<float>&)>> engines;
    size_t engine_top=0;double engine_seconds=.8;float engine_terms[4]={0.f,0.f,0.f,0.f};
    uint64_t engine_parents=0,engine_failures=0,engine_last=0;double engine_time=0.;
    std::vector<State> spare_boards;
    U overflow_seed=0,overflow_updates=0;
    Pool(bool side,size_t capacity):side(side),capacity(capacity) {
        states.push_back(from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"));
    }
};
// Weighted update (see prepare.py). Every board carries the probability, under the move model, of the
// opponent moves that led to it; a board reached in several ways gets the sum. Returns 0 when done,
// -1 on an error, and 1 when no board fits, so that the plain update can deal with that.
int observe_weighted(Pool& pool,const char* view) {
    try{
        auto start=Clock::now();
        Evidence evidence(view,pool.side);const bool enemy=pool.started&&!pool.pending;
        const size_t n=pool.states.size();
        if(!n)return 1;
        const bool have=pool.weights.size()==n;
        const float even=1.f/float(n);
        // History: a board reached in several ways keeps the remembered moves of its heaviest way in.
        struct Carry{float w=0.f,top=0.f;uint64_t memory=0;operator float() const{return w;}};
        const bool recall=pool.history&&pool.history->ready();const bool recalled=recall&&have&&pool.memory.size()==n;
        std::unordered_map<State,Carry,Hash> next;next.reserve(std::min(pool.capacity,n*2)+16);
        bool trimmed=false;
        std::vector<std::pair<float,State>> dropped;
        // Keep the heaviest `limit` boards. At the end of the update the heaviest of those dropped
        // become the reserve, as the next-ranked boards do in the plain update.
        auto trim=[&](size_t limit,bool last){
            if(next.size()<=limit||!limit)return;
            std::vector<float> w;w.reserve(next.size());
            for(auto& e:next)w.push_back(e.second);
            std::nth_element(w.begin(),w.begin()+(limit-1),w.end(),std::greater<float>());
            const float cut=w[limit-1];
            float spare_cut=std::numeric_limits<float>::infinity();
            if(last&&pool.spare_limit){
                size_t upto=std::min(w.size(),limit+pool.spare_limit);
                std::nth_element(w.begin()+limit,w.begin()+(upto-1),w.end(),std::greater<float>());
                spare_cut=w[upto-1];
            }
            size_t above=0;for(auto& e:next)above+=e.second>cut;
            size_t ties=limit-above;
            for(auto it=next.begin();it!=next.end();){
                if(it->second>cut||(it->second==cut&&ties&&ties--)){++it;continue;}
                if(it->second>=spare_cut&&dropped.size()<2*pool.spare_limit)dropped.emplace_back(it->second,it->first);
                it=next.erase(it);
            }
            trimmed=true;pool.trims++;
        };
        auto insert=[&](const State& child,float w,uint64_t memory){
            auto& c=next[child];c.w+=w;if(w>c.top){c.top=w;c.memory=memory;}
            if(next.size()>pool.capacity)trim(std::max<size_t>(1,pool.capacity/2),false);
        };
        pool.generated=0;
        if(enemy){
            auto maybe=[&](Move m){
                U to=bit(m.to),from=bit(m.from);
                return !((evidence.known&to)&&!(evidence.colors[!pool.side]&to))&&!((evidence.known&from)&&(evidence.occupied&from));
            };
            struct Weighted{State first;float second;uint64_t memory;Weighted(const State& s,float w,uint64_t m):first(s),second(w),memory(m){}};
            using Fit=std::vector<std::pair<int,State>>;
            // Engine values: for the heaviest boards that still fit, the engine's value of each opponent move joins the table.
            std::vector<std::vector<float>> refined;
            pool.engine_last=0;
            if(pool.engine_top&&!pool.engines.empty()){
                auto began=Clock::now();
                refined.resize(n);
                std::vector<uint32_t> order(n);
                for(size_t i=0;i<n;i++)order[i]=uint32_t(i);
                if(have)std::sort(order.begin(),order.end(),[&](uint32_t a,uint32_t b){return pool.weights[a]>pool.weights[b];});
                std::atomic<size_t> turn{0};std::atomic<uint64_t> done{0},failed{0};
                const double allowed=pool.engine_seconds;
                auto work=[&](size_t e){
                    std::vector<Move> list;std::vector<float> v;
                    for(;;){
                        size_t k=turn.fetch_add(1);
                        if(k>=n||done.load()>=pool.engine_top||std::chrono::duration<double>(Clock::now()-began).count()>=allowed)break;
                        const State& s=pool.states[order[k]];
                        list.clear();bool fits=false;
                        moves(s,s.turn,[&](Move m){
                            list.push_back(m);
                            if(fits||!maybe(m))return;
                            State child=apply(s,m);
                            fits=child.halfmove<100&&survived(child,!pool.side)&&evidence.matches(child);
                        });
                        if(!fits||list.size()<2||list.size()>256)continue;
                        try{
                            v.clear();
                            if(pool.engines[e](s,list,v)&&v.size()==list.size()){refined[order[k]]=v;done++;}
                            else failed++;
                        }catch(...){failed++;}
                    }
                };
                std::vector<std::thread> crew;
                for(size_t e=1;e<pool.engines.size();e++)crew.emplace_back(work,e);
                work(0);
                for(auto& member:crew)member.join();
                pool.engine_last=done.load();pool.engine_parents+=done.load();pool.engine_failures+=failed.load();
                pool.engine_time+=std::chrono::duration<double>(Clock::now()-began).count();
            }
            // The boards a parent leads to that fit what we now see, each with the parent's weight times
            // the model's probability of the move (mixed with an even spread so no move is ruled out).
            auto children=[&](const State& s,float w,std::vector<Weighted>& out,Fit& fit){
                Move list[256];int count=0;
                moves(s,s.turn,[&](Move m){if(count<256)list[count++]=m;});
                fit.clear();
                for(int i=0;i<count;i++){
                    if(!maybe(list[i]))continue;
                    State child=apply(s,list[i]);
                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))continue;
                    fit.emplace_back(i,child);
                }
                if(fit.empty())return;
                policy::Context context(s,pool.last_to);
                const uint64_t past=recalled?pool.memory[size_t(&s-pool.states.data())]:0;
                float z[256],top=-1e30f,total=0.f;
                const std::vector<float>* engine=nullptr;
                if(!refined.empty()){
                    const size_t at=size_t(&s-pool.states.data());
                    if(at<refined.size()&&refined[at].size()==size_t(count))engine=&refined[at];
                }
                float best=-2.f;
                if(engine)for(int i=0;i<count;i++)best=std::max(best,(*engine)[i]);
                for(int i=0;i<count;i++){
                    int f[policy::SLOTS];policy::features(s,context,list[i],f);
                    z[i]=pool.table->score(f);
                    if(recall)z[i]+=pool.history->weight[policy::history_entry(s,list[i],past)];
                    if(engine){
                        const float v=(*engine)[i];
                        z[i]+=pool.engine_terms[0]*v+pool.engine_terms[1]*std::min(best-v,.3f)
                             +pool.engine_terms[2]*(v>=best-1e-6f?1.f:0.f)+pool.engine_terms[3]*(v>=best-.03f?1.f:0.f);
                    }
                    top=std::max(top,z[i]);
                }
                for(int i=0;i<count;i++){z[i]=std::exp(z[i]-top);total+=z[i];}
                for(int i=0;i<count;i++)z[i]/=total;
                if(pool.book)if(const auto* entry=pool.book->find(s))pool.book->blend(*entry,list,count,z);
                const float scale=w*(1.f-pool.mix),floor=w*pool.mix/float(count);
                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor,recall?policy::remember(past,list[e.first]):0);
            };
            if(pool.threads<=1||n<8192){
                std::vector<Weighted> out;Fit fit;
                for(size_t i=0;i<n;i++){
                    out.clear();children(pool.states[i],have?pool.weights[i]:even,out,fit);
                    pool.generated+=out.size();
                    for(auto& e:out)insert(e.first,e.second,e.memory);
                }
            }else{
                // Producers build, filter and weigh boards; this thread adds up duplicates.
                std::mutex gate;std::condition_variable filled,drained;std::deque<std::vector<Weighted>> ready;
                std::atomic<size_t> cursor{0};std::atomic<bool> abandon{false};size_t working=pool.threads;
                std::exception_ptr failure;
                auto produce=[&](){
                    std::vector<Weighted> batch;batch.reserve(4096);Fit fit;
                    auto hand_over=[&](){
                        std::unique_lock<std::mutex> lock(gate);
                        drained.wait(lock,[&]{return ready.size()<64||abandon.load();});
                        ready.push_back(std::move(batch));batch.clear();batch.reserve(4096);filled.notify_one();
                    };
                    try{
                        for(;;){
                            size_t begin=cursor.fetch_add(256);
                            if(begin>=n||abandon.load())break;
                            size_t end=std::min(n,begin+256);
                            for(size_t i=begin;i<end;i++)children(pool.states[i],have?pool.weights[i]:even,batch,fit);
                            if(batch.size()>=4096)hand_over();
                        }
                        if(!batch.empty()&&!abandon.load())hand_over();
                    }catch(...){
                        std::lock_guard<std::mutex> lock(gate);
                        if(!failure)failure=std::current_exception();
                        abandon=true;
                    }
                    std::lock_guard<std::mutex> lock(gate);
                    working--;filled.notify_one();
                };
                std::vector<std::thread> crew;
                for(size_t t=0;t<pool.threads;t++)crew.emplace_back(produce);
                auto finish=[&](){
                    {std::lock_guard<std::mutex> lock(gate);abandon=true;}
                    drained.notify_all();
                    for(auto& member:crew)if(member.joinable())member.join();
                };
                try{
                    for(;;){
                        std::vector<Weighted> batch;
                        {
                            std::unique_lock<std::mutex> lock(gate);
                            filled.wait(lock,[&]{return !ready.empty()||working==0;});
                            if(ready.empty())break;
                            batch=std::move(ready.front());ready.pop_front();drained.notify_one();
                        }
                        pool.generated+=batch.size();
                        for(auto& e:batch)insert(e.first,e.second,e.memory);
                    }
                }catch(...){finish();throw;}
                for(auto& member:crew)member.join();
                if(failure)std::rethrow_exception(failure);
            }
        }else for(size_t i=0;i<n;i++){
            const State& s=pool.states[i];
            if(s.halfmove>=100||(pool.pending&&!survived(s,pool.side))||!evidence.matches(s))continue;
            insert(s,have?pool.weights[i]:even,recalled?pool.memory[i]:0);
        }
        if(next.empty())return 1;
        if(pool.keep)trim(pool.keep,true);
        double total=0.;for(auto& e:next)total+=e.second;
        if(!(total>0.))return 1;
        std::vector<State> boards;std::vector<float> weights;boards.reserve(next.size());weights.reserve(next.size());
        for(auto& e:next){boards.push_back(e.first);weights.push_back(float(e.second/total));}
        std::vector<uint64_t> memory;if(recall){memory.reserve(next.size());for(auto& e:next)memory.push_back(e.second.top>=pool.history_share*e.second.w?e.second.memory:0);}
        if(trimmed&&!dropped.empty()){
            std::sort(dropped.begin(),dropped.end(),[](const auto& a,const auto& b){return a.first>b.first;});
            if(dropped.size()>pool.spare_limit)dropped.resize(pool.spare_limit);
            pool.spare_boards.clear();pool.spare_boards.reserve(dropped.size());
            for(auto& e:dropped)pool.spare_boards.push_back(e.second);
            ++pool.overflow_updates;
        }
        pool.states.swap(boards);pool.weights.swap(weights);pool.memory.swap(memory);pool.started=true;pool.pending=false;pool.error.clear();
        pool.weighted_updates++;pool.weighted_seconds+=std::chrono::duration<double>(Clock::now()-start).count();
        return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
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
    auto& pool=*static_cast<Pool*>(p);try {pool.states={from_fen(fen)};pool.weights.clear();pool.last_to=-1;pool.started=false;pool.pending=false;pool.overflow_updates=0;return 0;}
    catch(const std::exception& e){pool.error=e.what();return -1;}
}
int fb_observe(void* p,const char* view,double seconds) {
    auto& pool=*static_cast<Pool*>(p);
    // The weighted update commits only when it succeeds; anything else is left to the plain update below.
    if(pool.table&&pool.table->ready()){int done=observe_weighted(pool,view);if(done==0)return 0;if(done<0)pool.weighted_failures++;}
    pool.weights.clear();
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
        if(enemy&&pool.threads>0){
            auto fast_start=Clock::now();
            // An exact test before the board is built: a destination we can see must now hold an enemy man,
            // and an origin we can see must now be empty.
            auto maybe=[&](Move m){
                U to=bit(m.to),from=bit(m.from);
                return !((evidence.known&to)&&!(evidence.colors[!pool.side]&to))&&!((evidence.known&from)&&(evidence.occupied&from));
            };
            auto children=[&](const State& s,std::vector<State>& out){
                moves(s,s.turn,[&](Move m){
                    if(!maybe(m))return;
                    State child=apply(s,m);
                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))return;
                    out.push_back(child);
                });
            };
            auto insert=[&](const State& child){
                if(sampling){sample.offer(child);return;}
                next.insert(child);
                if(next.size()>pool.capacity){
                    if(!pool.overflow_sample)throw std::runtime_error("capacity");
                    for(const auto& state:next)sample.offer(state);
                    decltype(next){}.swap(next);
                    sampling=true;
                }
            };
            if(pool.threads==1||pool.states.size()<8192){
                std::vector<State> out;
                for(const auto& s:pool.states){out.clear();children(s,out);for(const auto& child:out)insert(child);}
            }else{
                // Producers build and filter boards; this thread removes duplicates.
                std::mutex gate;std::condition_variable filled,drained;std::deque<std::vector<State>> ready;
                std::atomic<size_t> cursor{0};std::atomic<bool> abandon{false};size_t working=pool.threads;
                std::exception_ptr failure;
                auto produce=[&](){
                    std::vector<State> batch;batch.reserve(4096);
                    auto hand_over=[&](){
                        std::unique_lock<std::mutex> lock(gate);
                        drained.wait(lock,[&]{return ready.size()<64||abandon.load();});
                        ready.push_back(std::move(batch));batch.clear();batch.reserve(4096);filled.notify_one();
                    };
                    try{
                        for(;;){
                            size_t begin=cursor.fetch_add(256);
                            if(begin>=pool.states.size()||abandon.load())break;
                            size_t end=std::min(pool.states.size(),begin+256);
                            for(size_t i=begin;i<end;i++)children(pool.states[i],batch);
                            if(batch.size()>=4096)hand_over();
                        }
                        if(!batch.empty()&&!abandon.load())hand_over();
                    }catch(...){
                        std::lock_guard<std::mutex> lock(gate);
                        if(!failure)failure=std::current_exception();
                        abandon=true;
                    }
                    std::lock_guard<std::mutex> lock(gate);
                    working--;filled.notify_one();
                };
                std::vector<std::thread> crew;
                for(size_t n=0;n<pool.threads;n++)crew.emplace_back(produce);
                auto finish=[&](){
                    {std::lock_guard<std::mutex> lock(gate);abandon=true;}
                    drained.notify_all();
                    for(auto& member:crew)if(member.joinable())member.join();
                };
                try{
                    for(;;){
                        std::vector<State> batch;
                        {
                            std::unique_lock<std::mutex> lock(gate);
                            filled.wait(lock,[&]{return !ready.empty()||working==0;});
                            if(ready.empty())break;
                            batch=std::move(ready.front());ready.pop_front();drained.notify_one();
                        }
                        for(const auto& child:batch)insert(child);
                    }
                }catch(...){finish();throw;}
                for(auto& member:crew)member.join();
                if(failure)std::rethrow_exception(failure);
            }
            if(pool.verify&&!sampling){
                // Tests only: the submitted update must give the same set.
                auto plain_start=Clock::now();
                double fast_took=std::chrono::duration<double>(plain_start-fast_start).count();
                std::unordered_set<State,Hash> plain;
                for(const auto& s:pool.states)moves(s,s.turn,[&](Move m){
                    State child=apply(s,m);
                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))return;
                    plain.insert(child);
                });
                if(plain.size()<=pool.capacity){
                    if(plain.size()!=next.size())throw std::runtime_error("belief update check: sizes differ");
                    for(const auto& s:plain)if(!next.count(s))throw std::runtime_error("belief update check: boards differ");
                    pool.verified++;
                    if(pool.states.size()>=50000){pool.fast_seconds+=fast_took;pool.plain_seconds+=std::chrono::duration<double>(Clock::now()-plain_start).count();}
                }
            }
        }else for(const auto& s:pool.states) {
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
            if(next.empty()&&pool.repair&&!pool.states.empty()){
                // No tracked board fits. Fit the tracked boards to what we now see rather than going blind.
                try{
                    std::mt19937_64 random(pool.overflow_seed^(0x9e3779b97f4a7c15ULL*(pool.repairs+1)));
                    size_t stride=std::max<size_t>(1,pool.states.size()/40000);
                    auto began=Clock::now();
                    for(size_t i=0;i<pool.states.size()&&next.size()<20000;i+=stride){
                        if((i&255)==0&&std::chrono::duration<double>(Clock::now()-began).count()>.5)break;
                        for(int attempt=0;attempt<3;attempt++){
                            State s=pool.states[i];
                            if(enemy){s.turn=!s.turn;s.halfmove++;s.fullmove+=pool.side;}   // the opponent has moved
                            if(s.turn!=(enemy?pool.side:!pool.side))break;
                            if(refit(s,evidence,pool.side,enemy?!pool.side:pool.side,random)){next.insert(s);break;}
                        }
                    }
                }catch(...){next.clear();}
                if(!next.empty())pool.repairs++;
            }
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
        Move m=parse_move(text);pool.last_to=m.to;
        if(pool.weights.size()==pool.states.size()&&!pool.states.empty()){
            // Boards that our move makes identical add their weights.
            std::unordered_map<State,float,Hash> merged;merged.reserve(pool.states.size());
            const bool recalled=pool.memory.size()==pool.states.size();
            std::unordered_map<State,std::pair<float,uint64_t>,Hash> heaviest;if(recalled)heaviest.reserve(pool.states.size());
            for(size_t i=0;i<pool.states.size();i++){
                const auto& s=pool.states[i];
                bool legal=false;moves(s,s.turn,[&](Move a){legal|=a.from==m.from&&a.to==m.to&&a.promotion==m.promotion;});
                if(!legal)throw std::runtime_error("Inconsistent action set");
                const State child=apply(s,m);merged[child]+=pool.weights[i];
                if(recalled){auto& b=heaviest[child];if(pool.weights[i]>b.first)b={pool.weights[i],pool.memory[i]};}
            }
            std::vector<State> boards;std::vector<float> weights;boards.reserve(merged.size());weights.reserve(merged.size());
            for(auto& e:merged){boards.push_back(e.first);weights.push_back(e.second);}
            std::vector<uint64_t> memory;if(recalled){memory.reserve(merged.size());for(auto& e:merged){const auto& b=heaviest[e.first];memory.push_back(b.first>=pool.history_share*e.second?b.second:0);}}
            pool.states.swap(boards);pool.weights.swap(weights);pool.memory.swap(memory);pool.pending=true;return 0;
        }
        pool.weights.clear();
        std::unordered_set<State,Hash> next;next.reserve(pool.states.size());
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
        pool.weights.clear();
        pool.states.swap(next);return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
}
