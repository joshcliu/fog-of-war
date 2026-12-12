// Cold storage for positions at one observation boundary. Own piece types/squares,
// side to move and fullmove number are common to every entry in that anchor.
#pragma once

struct PrivateAnchorEntry {
    std::array<unsigned char, 24> bytes{};
};

struct PrivateAnchorLayout {
    State fixed;
    bool side;

    PrivateAnchorLayout(const State& example, bool mine) : fixed(example), side(mine) {
        for (U& pieces : fixed.pieces) pieces &= fixed.colors[side];
        fixed.colors[!side] = 0;
        fixed.promoted = 0;
    }

    static unsigned short compact_marks(U squares, U marked) {
        unsigned short bits = 0;
        for (unsigned index = 0; squares && marked; ++index) {
            U mask = bit(pop(squares));
            if (marked & mask) { bits |= 1u << index; marked &= ~mask; }
        }
        return bits;
    }

    static U expand_marks(U squares, unsigned short bits) {
        U out = 0;
        while (bits && squares) {
            U mask = bit(pop(squares));
            if (bits & 1u) out |= mask;
            bits >>= 1;
        }
        return out;
    }

    PrivateAnchorEntry pack(const State& board) const {
        constexpr U corners = U(1) | U(1)<<7 | U(1)<<56 | U(1)<<63;
        U mine = board.colors[side], enemy = board.colors[!side];
        if (mine != fixed.colors[side] || board.turn != fixed.turn || board.fullmove != fixed.fullmove ||
            __builtin_popcountll(mine)>16 || __builtin_popcountll(enemy)>16 || board.ep < -1 || board.ep >= 64 ||
            (board.rights & ~corners) || (board.promoted & ~(mine|enemy)))
            throw std::runtime_error("invalid shared anchor state");
        for (size_t i = 0; i < fixed.pieces.size(); ++i)
            if ((board.pieces[i]&mine) != fixed.pieces[i]) throw std::runtime_error("mixed own pieces");

        U kinds = 0, squares = enemy;
        const U low = board.pieces[1] | board.pieces[3] | board.pieces[5];
        const U middle = board.pieces[2] | board.pieces[3];
        const U high = board.pieces[4] | board.pieces[5];
        for (unsigned shift = 0; squares; shift += 3) {
            U mask = bit(pop(squares));
            U kind = U(bool(low&mask)) | U(bool(middle&mask))<<1 | U(bool(high&mask))<<2;
            kinds |= kind << shift;
        }
        PrivateAnchorEntry entry;
        auto& b = entry.bytes;
        std::memcpy(b.data(), &enemy, 8);
        for (unsigned i=0; i<6; ++i) b[8+i] = static_cast<unsigned char>(kinds >> (8*i));
        const auto enemy_marks = compact_marks(enemy, board.promoted & enemy);
        const auto own_marks = compact_marks(mine, board.promoted & mine);
        std::memcpy(b.data()+14, &enemy_marks, 2);
        std::memcpy(b.data()+16, &own_marks, 2);
        std::memcpy(b.data()+18, &board.halfmove, 4);
        b[22] = static_cast<unsigned char>(board.ep+1);
        b[23] = bool(board.rights&bit(0)) | (bool(board.rights&bit(7))<<1) |
                (bool(board.rights&bit(56))<<2) | (bool(board.rights&bit(63))<<3);
        return entry;
    }

    State unpack(const PrivateAnchorEntry& entry) const {
        const auto& b = entry.bytes;
        State board = fixed;
        U enemy;
        std::memcpy(&enemy, b.data(), 8);
        board.colors[!side] = enemy;
        U kinds = 0;
        for (unsigned i=0; i<6; ++i) kinds |= U(b[8+i]) << (8*i);
        for (U squares=enemy; squares; kinds >>= 3) board.pieces[kinds & 7] |= bit(pop(squares));
        unsigned short enemy_marks, own_marks;
        std::memcpy(&enemy_marks, b.data()+14, 2);
        std::memcpy(&own_marks, b.data()+16, 2);
        board.promoted = expand_marks(enemy, enemy_marks) | expand_marks(board.colors[side], own_marks);
        std::memcpy(&board.halfmove, b.data()+18, 4);
        board.ep = int(b[22])-1;
        const auto rights = b[23];
        board.rights = U(rights & 1) | U((rights>>1)&1)<<7 | U((rights>>2)&1)<<56 | U((rights>>3)&1)<<63;
        return board;
    }
};
static_assert(sizeof(U)==8 && sizeof(int)==4 && sizeof(unsigned short)==2 && sizeof(PrivateAnchorEntry)==24);
