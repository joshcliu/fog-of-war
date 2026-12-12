// Move model: how likely each legal move is for the side to move, from a table of fitted weights
// over cheap facts about the move. A compatible board is then weighted by the moves that lead to it.
//
// Included after belief.cpp (State, Move, moves, apply, attacked, slides, pawns, knights, kings).
// The same code extracts the training rows (extract.cpp) and scores moves inside the worker, so the
// fitted table and the worker cannot disagree about what a feature means.
//
// A move's score is the sum of one table entry per slot; entry 0 is "nothing" and is fixed at 0.
// Squares are seen from the mover's side (black's are flipped top to bottom).
//   A  move number (14 bands) x piece x destination
//   B  phase (3) x piece x origin
//   C  piece x origin x destination
//   D  capture: piece x victim x whether the destination is attacked by the other side
//   E  capture of the man that just moved: victim
//   F  landing square: piece x cheapest enemy attacker of it x whether another own man covers it
//   G  origin square: piece x cheapest enemy attacker of it
//   H  what the piece attacks from its new square: piece x best target x whether the other side can
//      see the new square x whether that target is unguarded
//   I  phase x piece x distance from the new square to the enemy king
//   J  castling (two sides), promotion (four pieces), en passant
//   K  the move leaves the mover's own king capturable: by a man the mover could see, or only by unseen men
#pragma once
#include <unordered_map>

namespace policy {
constexpr int SLOTS=11;
constexpr int A0=1,A_N=14*6*64;
constexpr int B0=A0+A_N,B_N=3*6*64;
constexpr int C0=B0+B_N,C_N=6*64*64;
constexpr int D0=C0+C_N,D_N=6*6*2;
constexpr int E0=D0+D_N,E_N=6;
constexpr int F0=E0+E_N,F_N=6*6*2;
constexpr int G0=F0+F_N,G_N=6*6;
constexpr int H0=G0+G_N,H_N=6*6*2*2;
constexpr int I0=H0+H_N,I_N=3*6*8;
constexpr int J0=I0+I_N,J_N=7;
constexpr int K0=J0+J_N,K_N=2;
constexpr int TOTAL=K0+K_N;

inline int stage_of(int n){return n<=10?std::max(1,n)-1:n<=15?10:n<=25?11:n<=40?12:13;}
inline int phase_of(int n){return n<=10?0:n<=30?1:2;}
// Attackers by class: 1 pawn, 2 knight or bishop, 3 rook, 4 queen, 5 king.
constexpr int piece_class[6]={1,2,2,3,4,5};
struct Attack {
    U cls[6]{};      // squares attacked by each class
    U one=0,two=0;   // attacked by at least one / at least two men
    int lowest(int square) const {U b=bit(square);for(int c=1;c<6;c++)if(cls[c]&b)return c;return 0;}
};
inline Attack attack_maps(const State& s,bool side) {
    Attack a;U own=s.colors[side],occupied=s.occupied();
    auto add=[&](int c,U m){a.cls[c]|=m;a.two|=a.one&m;a.one|=m;};
    for(int p=0;p<6;p++){
        U men=s.pieces[p]&own;
        while(men){
            int q=pop(men);
            add(piece_class[p],p==0?pawns[side][q]:p==1?knights[q]:p==5?kings[q]:slides(q,occupied,p!=3,p!=2));
        }
    }
    return a;
}
// Everything about the position that does not depend on the move.
struct Context {
    bool mover;int flip,stage,phase,enemy_king,own_king,previous_to;
    U occupied,enemy,shield;bool king_attacked;
    Attack mine,theirs;
    Context(const State& s,int previous_to_):mover(s.turn),flip(s.turn?0:56),stage(stage_of(s.fullmove)),phase(phase_of(s.fullmove)),
        previous_to(previous_to_),occupied(s.occupied()),enemy(s.colors[!s.turn]),mine(attack_maps(s,s.turn)),theirs(attack_maps(s,!s.turn)) {
        U k=s.pieces[5]&enemy;enemy_king=k?__builtin_ctzll(k):-1;
        U mk=s.pieces[5]&s.colors[mover];own_king=mk?__builtin_ctzll(mk):-1;
        // Own men that are the first thing on a line from our king: moving one may open the line.
        shield=own_king<0?0:slides(own_king,occupied,true,true)&s.colors[mover];
        king_attacked=own_king>=0&&(theirs.one&bit(own_king));
    }
};
// Does the move leave the mover's king capturable? 0 no, 1 by a man the mover could see, 2 only by unseen men.
inline int king_left(const State& s,const Context& c,Move m,int piece,bool en_passant) {
    if(c.own_king<0)return 0;
    if(!(piece==5||c.king_attacked||(c.shield&bit(m.from))||en_passant))return 0;
    State child=::apply(s,m);
    U k=child.pieces[5]&child.colors[c.mover];
    if(!k)return 0;
    int square=__builtin_ctzll(k);bool them=!c.mover;
    U own=child.colors[them],occupied=child.occupied();
    U attackers=((pawns[!them][square]&child.pieces[0])|(knights[square]&child.pieces[1])|(kings[square]&child.pieces[5])|
                 (slides(square,occupied,true,false)&(child.pieces[2]|child.pieces[4]))|
                 (slides(square,occupied,false,true)&(child.pieces[3]|child.pieces[4])))&own;
    if(!attackers)return 0;
    return (attackers&c.mine.one)?1:2;
}
inline void features(const State& s,const Context& c,Move m,int* out) {
    for(int i=0;i<SLOTS;i++)out[i]=0;
    const int piece=s.kind(m.from),from=m.from^c.flip,to=m.to^c.flip;
    const U tb=bit(m.to);
    const bool en_passant=piece==0&&m.to==s.ep&&!(c.occupied&tb)&&m.from%8!=m.to%8;
    const int victim=(c.enemy&tb)?s.kind(m.to):en_passant?0:-1;
    const int low_to=c.theirs.lowest(m.to);
    out[0]=A0+(c.stage*6+piece)*64+to;
    out[1]=B0+(c.phase*6+piece)*64+from;
    out[2]=C0+(piece*64+from)*64+to;
    if(victim>=0){
        out[3]=D0+(piece*6+victim)*2+(low_to!=0);
        if(m.to==c.previous_to)out[4]=E0+victim;
    }
    const bool push=piece==0&&m.from%8==m.to%8;
    const bool covered=((push?c.mine.one:c.mine.two)&tb)!=0;
    out[5]=F0+(piece*6+low_to)*2+covered;
    out[6]=G0+piece*6+c.theirs.lowest(m.from);
    {
        const int moved=m.promotion>=0?m.promotion:piece;
        const U occupied=(c.occupied&~bit(m.from))|tb;
        U reach=moved==0?pawns[c.mover][m.to]:moved==1?knights[m.to]:moved==5?kings[m.to]:slides(m.to,occupied,moved!=3,moved!=2);
        reach&=c.enemy&~tb;
        int best=0;U targets=0;
        if(reach){
            static const int order[5]={5,4,3,2,1};          // king, queen, rook, minor, pawn
            for(int cls:order){
                U of=cls==5?s.pieces[5]:cls==4?s.pieces[4]:cls==3?s.pieces[3]:cls==2?(s.pieces[1]|s.pieces[2]):s.pieces[0];
                if(reach&of){best=cls;targets=reach&of;break;}
            }
        }
        const bool loose=best&&(targets&~c.theirs.one);
        out[7]=H0+((piece*6+best)*2+(low_to!=0))*2+loose;
    }
    if(c.enemy_king>=0){
        int distance=std::max(std::abs(m.to%8-c.enemy_king%8),std::abs(m.to/8-c.enemy_king/8));
        out[8]=I0+(c.phase*6+piece)*8+std::min(7,distance);
    }
    if(piece==5&&std::abs(m.to-m.from)==2)out[9]=J0+(m.to>m.from?0:1);
    else if(m.promotion>=1)out[9]=J0+1+m.promotion;
    else if(en_passant)out[9]=J0+6;
    if(int left=king_left(s,c,m,piece,en_passant))out[10]=K0+left-1;
}
// Opening book: how often each move was played, in saved arena games, from exactly what the mover could
// see. In the first moves a bot sees little of the other side, so its move depends almost only on its
// own earlier moves, and bots repeat their openings. The book's share of the probability grows with
// how often the view was seen (count / (count + 4), at most `cap`); the table supplies the rest.
inline U view_key(const State& s,bool side) {
    const U seen=visible(s,side);
    U h=side?0x51ed270b3a1f1d5bULL:0x9e3779b97f4a7c15ULL;
    auto mix=[&](U x){x^=x>>30;x*=0xbf58476d1ce4e5b9ULL;x^=x>>27;x*=0x94d049bb133111ebULL;x^=x>>31;h^=x+0x9e3779b97f4a7c15ULL+(h<<6)+(h>>2);};
    mix(seen);
    for(int p=0;p<6;p++)mix(s.pieces[p]&seen);
    mix(s.colors[0]&seen);mix(s.colors[1]&seen);
    mix(s.rights&(side?U(255):(U(255)<<56)));
    return h;
}
inline uint32_t move_code(Move m){return uint32_t(m.from)|(uint32_t(m.to)<<6)|(uint32_t(m.promotion+1)<<12);}
struct Book {
    struct Entry {uint32_t total=0;std::vector<std::pair<uint32_t,uint32_t>> moves;};   // (move code, times played)
    std::unordered_map<U,Entry> views;
    int last_move=14;      // views were collected up to this move number
    float cap=.8f;
    // File: u64 number of views, then per view u64 key, u32 total, u32 moves, and (u32 code, u32 count) per move.
    bool load(const std::string& path) {
        FILE* file=std::fopen(path.c_str(),"rb");
        if(!file)return false;
        std::unordered_map<U,Entry> read;uint64_t count=0;bool good=std::fread(&count,8,1,file)==1&&count<50000000;
        for(uint64_t i=0;good&&i<count;i++){
            U key=0;uint32_t head[2];
            good=std::fread(&key,8,1,file)==1&&std::fread(head,4,2,file)==2&&head[1]<=4096;
            if(!good)break;
            Entry entry;entry.total=head[0];entry.moves.resize(head[1]);
            for(auto& move:entry.moves){uint32_t pair[2];good=good&&std::fread(pair,4,2,file)==2;move={pair[0],pair[1]};}
            if(good)read.emplace(key,std::move(entry));
        }
        good=good&&std::fgetc(file)==EOF;
        std::fclose(file);
        if(!good)return false;
        views.swap(read);return true;
    }
    bool ready() const {return !views.empty();}
    const Entry* find(const State& s) const {
        if(s.fullmove>last_move)return nullptr;
        auto it=views.find(view_key(s,s.turn));
        return it==views.end()?nullptr:&it->second;
    }
    // Blend the book into probabilities p (summing to 1) of the listed moves.
    void blend(const Entry& entry,const Move* list,int count,float* p) const {
        const float share=std::min(cap,float(entry.total)/(float(entry.total)+4.f));
        for(int i=0;i<count;i++){
            const uint32_t code=move_code(list[i]);float played=0.f;
            for(auto& move:entry.moves)if(move.first==code){played=float(move.second);break;}
            p[i]=share*played/float(entry.total)+(1.f-share)*p[i];
        }
    }
};
// Does a move by `side` (the side to move) leave its own king capturable? KingWatch holds what does
// not depend on the move, so that most moves are answered without building the resulting board.
struct KingWatch {
    int king;bool hit;U shield;
    KingWatch(const State& s,bool side) {
        U k=s.pieces[5]&s.colors[side];king=k?__builtin_ctzll(k):-1;
        hit=king>=0&&attacked(s,king,!side);
        shield=king<0?0:slides(king,s.occupied(),true,true)&s.colors[side];
    }
};
inline bool king_falls(const State& s,const KingWatch& watch,Move m,bool side) {
    if(watch.king<0)return true;
    const int piece=s.kind(m.from);
    const bool en_passant=piece==0&&m.to==s.ep&&!(s.occupied()&bit(m.to))&&m.from%8!=m.to%8;
    if(!(piece==5||watch.hit||(watch.shield&bit(m.from))||en_passant))return false;
    State child=::apply(s,m);
    U k=child.pieces[5]&child.colors[side];
    return !k||attacked(child,__builtin_ctzll(k),!side);
}
// The fitted table. Empty until load() succeeds.
struct Table {
    std::vector<float> weight;
    bool load(const std::string& path) {
        FILE* file=std::fopen(path.c_str(),"rb");
        if(!file)return false;
        std::vector<float> w(TOTAL);
        size_t got=std::fread(w.data(),sizeof(float),TOTAL,file);
        bool whole=got==size_t(TOTAL)&&std::fgetc(file)==EOF;
        std::fclose(file);
        if(!whole)return false;
        w[0]=0.f;weight.swap(w);return true;
    }
    bool ready() const {return !weight.empty();}
    float score(const int* f) const {float z=0.f;for(int i=0;i<SLOTS;i++)z+=weight[f[i]];return z;}
};
// History (worker fast58): how a move relates to the mover's own last four moves. The belief carries those
// moves per board: the newest in the low 12 bits (from | to<<6), older ones above it, and how many are
// known (0 to 4) from bit 48 up. One weight per entry is added to the table's score of the move:
//   1 + man moved + 6*(2*age + back) + 60*shuffle + 180*late        (0 while nothing is known)
// age 1..4: the man is the one the mover moved that many of its moves ago (0: none of the four); back: the
// move returns it to where it came from then; shuffle: 1 if the mover's last move took back the one before,
// 2 if that one also took back the one before it; late: from the mover's move 21 on.
const int HISTORY=361;
inline uint64_t remember(uint64_t memory,Move m) {
    const uint64_t known=std::min<uint64_t>(4,(memory>>48)+1);
    return (known<<48)|((memory&0xFFFFFFFFFULL)<<12)|uint64_t(m.from)|(uint64_t(m.to)<<6);
}
inline int history_entry(const State& s,Move m,uint64_t memory) {
    const int known=int(memory>>48);
    if(!known)return 0;
    auto from=[&](int k){return int(memory>>(12*k))&63;};
    auto to=[&](int k){return int(memory>>(12*k+6))&63;};
    auto undoes=[&](int a,int b){return known>b&&from(a)==to(b)&&to(a)==from(b);};
    const int shuffle=undoes(0,1)?(undoes(1,2)?2:1):0;
    int age=0;
    for(int k=0;k<known;k++)if(m.from==to(k)){age=k+1;break;}
    const int back=age&&m.to==from(age-1);
    return 1+s.kind(m.from)+6*(2*age+back)+60*shuffle+180*(s.fullmove>20);
}
struct History {
    std::vector<float> weight;
    bool load(const std::string& path) {
        FILE* file=std::fopen(path.c_str(),"rb");
        if(!file)return false;
        std::vector<float> w(HISTORY);
        size_t got=std::fread(w.data(),sizeof(float),HISTORY,file);
        bool whole=got==size_t(HISTORY)&&std::fgetc(file)==EOF;
        std::fclose(file);
        if(!whole)return false;
        w[0]=0.f;weight.swap(w);return true;
    }
    bool ready() const {return !weight.empty();}
};
}
