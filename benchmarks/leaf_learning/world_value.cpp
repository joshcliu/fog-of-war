// Feature extraction for a complete hypothetical world. Square numbers match python-chess.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>

namespace {
using Mask = std::uint64_t;
using Position = std::array<int, 64>; // 1..6 for White, -1..-6 for Black
constexpr int features = 44;
constexpr int directions[8][2] = {{1,0},{-1,0},{0,1},{0,-1},{1,1},{-1,1},{1,-1},{-1,-1}};
constexpr int knights[8][2] = {{1,2},{2,1},{-1,2},{-2,1},{1,-2},{2,-1},{-1,-2},{-2,-1}};
bool inside(int x,int y) {return x>=0 && x<8 && y>=0 && y<8;}
Mask bit(int s) {return Mask{1}<<s;}
int count(Mask m) {return __builtin_popcountll(m);}
Mask attacks(const Position& p,int s) {
    const int piece=p[s], type=std::abs(piece), x=s%8, y=s/8;
    Mask result=0;
    if(type==1) {
        for(int dx:{-1,1}) if(inside(x+dx,y+(piece>0?1:-1))) result|=bit(s+dx+(piece>0?8:-8));
    } else if(type==2) {
        for(auto& offset:knights) if(inside(x+offset[0],y+offset[1]))
            result|=bit(x+offset[0]+8*(y+offset[1]));
    } else {
        for(int d=0;d<8;++d) {
            if((type==3 && d<4)||(type==4 && d>=4)) continue;
            int a=x,b=y;
            while(inside(a+=directions[d][0],b+=directions[d][1])) {
                int to=a+8*b; result|=bit(to);
                if(p[to] || type==6) break;
            }
        }
    }
    return result;
}
void describe(const Position& p,bool white_to_move,double* out) {
    double f[2][features]={};
    Mask own[2]={}, control[2]={}, by_square[64]={};
    int king[2]={-1,-1};
    for(int s=0;s<64;++s) if(p[s]) {
        int c=p[s]<0, t=std::abs(p[s]);
        own[c]|=bit(s);
        if(t==6) king[c]=s;
        by_square[s]=attacks(p,s); control[c]|=by_square[s];
    }
    for(int c=0;c<2;++c) {
        int k=king[c], other=king[1-c];
        f[c][0]=count(control[c])/32.;
        f[c][1]=count(control[c]&~control[1-c])/32.;
        f[c][2]=count(own[1-c]&control[c])/8.;
        f[c][3]=count(own[1-c]&control[c]&~control[1-c])/5.;
        f[c][4]=(c==!white_to_move);
        if(k>=0 && other>=0) {
            f[c][5]=count(by_square[k]&~own[c]&~control[1-c])/8.;
            f[c][6]=count(by_square[k]&own[c])/8.;
            f[c][7]=bool(control[c]&bit(other));
            f[c][8]=count(control[c]&by_square[other])/8.;
        }
        for(int s=0;s<64;++s) if((own[c]&bit(s))!=0) {
            const int type=std::abs(p[s])-1, x=s%8, y=c?7-s/8:s/8;
            f[c][9+type]+=1./(type==0?8.:2.);
            f[c][15+type]+=count(by_square[s]&~own[c])/24.;
            f[c][21+type]+=bool(control[1-c]&bit(s)) && !(control[c]&bit(s));
            // Per-piece combinations of advancement and proximity to the enemy king.
            if(other>=0) {
                int dist=std::max(std::abs(x-other%8),std::abs(s/8-other/8));
                f[c][27+type]+=(7-dist)/14.;
                if(dist<=2) f[c][33+type]+=.5;
            }
            if(type<5) f[c][39+type]+=y/14.;
        }
    }
    for(int i=0;i<features;++i) out[i]=f[0][i]-f[1][i];
}
Position restore(const Mask* masks) {
    Position p{};
    for(int j=0;j<12;++j) for(Mask m=masks[j];m;m&=m-1) p[__builtin_ctzll(m)]=(j%6+1)*(j<6?1:-1);
    return p;
}
Position child(Position p,int move) {
    int src=move&63, dst=(move>>6)&63, promotion=move>>12, piece=p[src];
    if(std::abs(piece)==1 && src%8!=dst%8 && !p[dst]) p[dst+(piece>0?-8:8)]=0;
    if(std::abs(piece)==6 && std::abs(dst-src)==2) {
        int rook=src/8*8+(dst>src?7:0);
        p[(src+dst)/2]=p[rook];p[rook]=0;
    }
    p[src]=0;p[dst]=promotion?(piece>0?promotion:-promotion):piece;
    return p;
}
}
extern "C" void position_features(const Mask* masks,int white,double* out) {describe(restore(masks),white,out);}
extern "C" void children_features(const Mask* masks,int white,const int* moves,int n,double* out) {
    auto board=restore(masks);
    for(int i=0;i<n;++i) describe(child(board,moves[i]),!white,out+features*i);
}
extern "C" void correct_values(const Mask* masks,int white,const int* moves,int n,double* white_scores,const double* weights) {
    auto board=restore(masks);
    for(int i=0;i<n;++i) {
        double f[features];describe(child(board,moves[i]),!white,f);
        double raw=white_scores[i], delta=weights[features]*raw;
        for(int j=0;j<features;++j) delta+=weights[j]*f[j];
        white_scores[i]=std::clamp(raw+.5*delta,-1.,1.);
    }
}
