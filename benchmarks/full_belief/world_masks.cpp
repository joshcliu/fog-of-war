// Bulk input and scalar control for the private-belief attack index.
#include "tactics.cpp"
#include <cstdint>

extern "C" int index_worlds(const char** fens, int n, uint64_t* masks, int8_t* own, int* side) {
    if (n < 1) return -1;
    try {
        const int words=(n+63)/64;
        for (int i=0;i<n;++i) {
            const Board b(fens[i]);
            if (i==0) *side=b.side;
            if (b.side!=*side) return -2;
            const uint64_t bit=uint64_t(1)<<(i%64);
            for (int s=0;s<64;++s) {
                const int p=b.squares[s]*b.side;
                if (i==0) own[s]=p>0?p:0;
                if (own[s]!=(p>0?p:0)) return -3;
                if (p>=0) continue;
                masks[s*words+i/64] |= bit;
                masks[(-p*64+s)*words+i/64] |= bit;
            }
        }
        return 0;
    } catch (...) {return -1;}
}

extern "C" int scalar_worlds(const char** fens,int n,const char** names,int m,int32_t* out) {
    try {
        std::vector<Move> moves;
        for (int j=0;j<m;++j) moves.emplace_back(names[j]);
        for (int i=0;i<n;++i) {
            const Board b(fens[i]);
            for (int j=0;j<m;++j) {
                const Move mv=moves[j];
                const int p=b.squares[mv.a]*b.side, side=b.side;
                if (p<=0) return -2;
                if (b.squares[mv.b]==-side*king) continue;
                auto after=b.squares;
                if (p==pawn && (mv.a%8!=mv.b%8) && !after[mv.b])
                    after[mv.b-8*side]=0;
                after[mv.a]=0;
                after[mv.b]=side*(mv.prom?mv.prom:p);
                if (p==king && std::abs(mv.b-mv.a)==2) {
                    after[mv.a+(mv.b>mv.a?3:-4)]=0;
                    after[mv.a+(mv.b>mv.a?1:-1)]=side*rook;
                }
                // Address each output by the piece's square after this candidate move.
                for (int s=0;s<64;++s) {
                    if (after[s]*side<=pawn || !attacked(after,s,-side)) continue;
                    ++out[(j*64+s)*2];
                    if (!attacked(after,s,side)) ++out[(j*64+s)*2+1];
                }
            }
        }
        return 0;
    } catch (...) {return -1;}
}
