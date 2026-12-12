// Offline and opt-in lookup of immediate Fog of War replies for a private move menu.
#include <array>
#include <cctype>
#include <cstdlib>
#include <stdexcept>
#include <string>
#include <sstream>
#include <vector>

namespace {
using Squares = std::array<int, 64>;
constexpr int pawn=1, knight=2, bishop=3, rook=4, queen=5, king=6;
constexpr unsigned invalid=16, win=8, capture=4, recapture=2, danger=1;
constexpr int rays[][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
constexpr int leaps[][2]={{1,2},{1,-2},{-1,2},{-1,-2},{2,1},{2,-1},{-2,1},{-2,-1}};
int square(int x,int y) {return (x>=0 && x<8 && y>=0 && y<8) ? 8*y+x : -1;}
int offset(int s,int dx,int dy) {return square(s%8+dx,s/8+dy);}
int parse_sq(const std::string &s) {return s.size()==2 ? square(s[0]-'a',s[1]-'1') : -1;}
int role(char c) {
    const std::string pieces="pnbrqk";
    auto index=pieces.find(std::tolower(static_cast<unsigned char>(c)));
    if(index==std::string::npos) throw std::runtime_error("invalid piece");
    return static_cast<int>(index)+1;
}
struct Board {
    Squares squares{};
    int side, own_king=-1, ep;
    std::string rights;
    explicit Board(const char* fen) {
        std::string layout, turn, ep_text;
        std::istringstream in(fen);
        if(!(in>>layout>>turn>>rights>>ep_text) || (turn!="w"&&turn!="b")) throw std::runtime_error("invalid FEN");
        side=turn=="w"?1:-1;
        ep=parse_sq(ep_text);
        int x=0,y=7;
        for(char c:layout) {
            if(c=='/') {if(x!=8) throw std::runtime_error("short FEN rank"); x=0;--y;continue;}
            if(c=='~') continue;
            if(c>='1'&&c<='8') {x+=c-'0';continue;}
            int sq=square(x++,y);
            if(sq<0) throw std::runtime_error("FEN square out of bounds");
            int p=std::isupper(static_cast<unsigned char>(c))?role(c):-role(c);
            squares[sq]=p;
            if(p==side*king) own_king=sq;
        }
        if(x!=8 || y!=0 || own_king<0) throw std::runtime_error("invalid FEN layout or moving king");
    }
};
struct Move {
    int a,b,prom;
    explicit Move(std::string s):a(parse_sq(s.substr(0,2))),b(parse_sq(s.substr(2,2))),prom(s.size()==5?role(s[4]):0) {
        if(a<0 || b<0 || a==b || (s.size()!=4 && s.size()!=5)) throw std::runtime_error("invalid UCI");
    }
};
int sign(int x) {return (x>0)-(x<0);}
bool attacked(const Squares &s,int at,int side) {
    for(int dx:{-1,1}) {
        int i=offset(at,dx,-side);
        if(i>=0 && s[i]==side*pawn) return true;
    }
    for(const auto &step:leaps) {
        int i=offset(at,step[0],step[1]);
        if(i>=0 && s[i]==side*knight) return true;
    }
    for(unsigned j=0;j<8;++j) {
        int i=offset(at,rays[j][0],rays[j][1]);
        if(i>=0 && s[i]==side*king) return true;
        while(i>=0 && s[i]==0) i=offset(i,rays[j][0],rays[j][1]);
        if(i>=0 && (s[i]==side*queen || s[i]==side*(j<4?rook:bishop))) return true;
    }
    return false;
}
unsigned evaluate(const Board &p,const Move &m) {
    const int a=m.a,b=m.b,side=p.side;
    int piece=p.squares[a]*side, target=p.squares[b]*side;
    if(piece<=0 || target>0) return invalid;
    int dx=b%8-a%8, dy=b/8-a/8, ax=std::abs(dx), ay=std::abs(dy);
    bool ep=false, castle=false;
    switch(piece) {
    case pawn:
        if((b/8==(side>0?7:0))!=(m.prom!=0) || (m.prom && (m.prom<knight || m.prom>queen))) return invalid;
        if(ax==1 && dy==side) {
            if(target==0) {
                if(b!=p.ep || p.squares[b-8*side]!=-side*pawn) return invalid;
                ep=true;
            }
        } else if(dx==0 && dy==side && target==0) {
            // Single push.
        } else if(!(dx==0 && dy==2*side && a/8==(side>0?1:6) && target==0 && p.squares[a+8*side]==0)) return invalid;
        break;
    case knight: if(ax*ay!=2) return invalid; break;
    case king:
        if(ax>1 || ay>1) {
            int home=(side==1?0:56);
            if(a!=home+4 || (b!=home+2 && b!=home+6)) return invalid;
            char right=dx>0?'K':'Q';
            if(side<0) right=static_cast<char>(std::tolower(right));
            int rook_sq=home+(dx>0?7:0);
            if(p.rights.find(right)==std::string::npos || p.squares[rook_sq]!=side*rook) return invalid;
            for(int s=a+sign(dx);s!=rook_sq;s+=sign(dx)) if(p.squares[s]) return invalid;
            castle=true;
        }
        break;
    default: {
        bool diagonal=ax==ay, straight=dx==0 || dy==0;
        if(!(diagonal || straight) || (piece==bishop && !diagonal) || (piece==rook && !straight)) return invalid;
        int step=sign(dx)+8*sign(dy);
        for(int s=a+step;s!=b;s+=step) if(p.squares[s]) return invalid;
        break;
    }}
    if(m.prom && piece!=pawn) return invalid;
    if(target==-king) return win;
    Squares after=p.squares;
    after[a]=0;
    after[b]=side*(m.prom?m.prom:piece);
    if(ep) after[b-8*side]=0;
    if(castle) {
        after[a+(dx>0?3:-4)]=0;
        after[a+sign(dx)]=side*rook;
    }
    unsigned flags=attacked(after,piece==king?b:p.own_king,-side)?danger:0;
    if(ep || target<0) {
        flags|=capture;
        if(attacked(after,b,-side)) flags|=recapture;
    }
    return flags;
}
}
extern "C" int tactical_rows(const char **fens,int n,const char **moves,int m,unsigned char *out) {
    try {
        std::vector<Move> menu;
        for(int j=0;j<m;++j) menu.emplace_back(moves[j]);
        for(int i=0;i<n;++i) {
            Board board(fens[i]);
            for(int j=0;j<m;++j) out[i*m+j]=static_cast<unsigned char>(evaluate(board,menu[j]));
        }
        return 0;
    } catch(const std::exception &) {return -1;}
}
