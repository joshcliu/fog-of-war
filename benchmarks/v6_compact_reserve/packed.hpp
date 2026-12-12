// Exact storage for a cold Fogitos chess board. Four bit planes identify every occupied piece.
#pragma once
#include <array>
struct PackedBoard {
    std::array<unsigned char,50> bytes{};
    explicit PackedBoard(const State& s) {
        using namespace std;
        constexpr U corners=U(1)|U(1)<<7|U(1)<<56|U(1)<<63;
        if((s.rights & ~corners) || s.ep < -1 || s.ep>=64)throw runtime_error("invalid native chess metadata");
        static_assert(sizeof(int)==4 && sizeof(U)==8);
        U planes[]={s.pieces[0]|s.pieces[2]|s.pieces[4],
                    s.pieces[1]|s.pieces[2]|s.pieces[5],
                    s.pieces[3]|s.pieces[4]|s.pieces[5],
                    s.colors[1],s.promoted};
        memcpy(bytes.data(),planes,sizeof planes);
        memcpy(bytes.data()+40,&s.halfmove,4);memcpy(bytes.data()+44,&s.fullmove,4);
        bytes[48]=(s.ep+1)|(int(s.turn)<<7);
        bytes[49]=int(bool(s.rights&bit(0))) | (int(bool(s.rights&bit(7)))<<1) |
                  (int(bool(s.rights&bit(56)))<<2) | (int(bool(s.rights&bit(63)))<<3);
    }
    State board() const {
        State s;
        U p[5];std::memcpy(p,bytes.data(),sizeof p);
        U x=p[0],y=p[1],z=p[2];
        s.pieces={x&~y&~z,~x&y&~z,x&y&~z,~x&~y&z,x&~y&z,~x&y&z};
        s.colors={ (x|y|z)&~p[3], p[3] };s.promoted=p[4];
        std::memcpy(&s.halfmove,bytes.data()+40,4);std::memcpy(&s.fullmove,bytes.data()+44,4);
        s.ep=int(bytes[48]&127)-1;s.turn=bytes[48]>>7;
        auto rights=bytes[49];s.rights=(U(rights&1))|(U((rights>>1)&1)<<7)|
                                       (U((rights>>2)&1)<<56)|(U((rights>>3)&1)<<63);
        return s;
    }
};

struct PackedRank {
    U priority;
    PackedBoard key;
    bool operator<(const PackedRank& other) const {
        if(priority!=other.priority)return priority<other.priority;
        if(key.bytes==other.key.bytes)return false;
        // Hash collisions use the same tie-break as submitted v6.
        return RankedBoard{priority,key.board()}<RankedBoard{priority,other.key.board()};
    }
};
struct PackedSample {
    size_t limit;
    U salt;
    std::set<PackedRank> kept;
    void offer(const State& board){
        U h=U(Hash{}(board))^salt;
        h=(h^(h>>30))*0xbf58476d1ce4e5b9ULL;
        h=(h^(h>>27))*0x94d049bb133111ebULL;
        U rank=h^(h>>31);
        if(kept.size()==limit && rank>kept.rbegin()->priority)return;
        PackedRank entry{rank,PackedBoard(board)};
        if(kept.size()==limit && !(entry<*kept.rbegin()))return;
        if(kept.insert(entry).second && kept.size()>limit)kept.erase(std::prev(kept.end()));
    }
};
