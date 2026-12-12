// Each line needs only its six interior blockers. The two endpoints are
// always included when reached, whether occupied or empty.
namespace ray_lookup {
struct Tables {
    U line[4][64]{};
    U attack[4][64][64]{};

    Tables() {
        constexpr int df[4] = {1, 0, 1, 1};
        constexpr int dr[4] = {0, 1, 1, -1};
        for (int axis = 0; axis < 4; ++axis) {
            for (int square = 0; square < 64; ++square) {
                for (int key = 0; key < 64; ++key) {
                    for (int direction : {-1, 1}) {
                        int f = square % 8, r = square / 8;
                        for (;;) {
                            f += direction * df[axis];
                            r += direction * dr[axis];
                            if (f < 0 || f >= 8 || r < 0 || r >= 8) break;
                            const U target = bit(r * 8 + f);
                            line[axis][square] |= target;
                            attack[axis][square][key] |= target;
                            const int coordinate = axis == 1 ? r : f;
                            if ((unsigned(key) << 1) & (1u << coordinate)) break;
                        }
                    }
                }
            }
        }
    }
};

inline const Tables& tables() {
    static const Tables value;
    return value;
}

inline U slides(int square, U occupied, bool diagonal, bool straight) {
    const Tables& t = tables();
    U result = 0;
    if (straight) {
        unsigned rank = unsigned((occupied >> (square & 56)) >> 1) & 63;
        U fileBits = (occupied >> (square & 7)) & 0x0101010101010101ULL;
        unsigned file = unsigned((fileBits * 0x0102040810204080ULL) >> 57) & 63;
        result = t.attack[0][square][rank] | t.attack[1][square][file];
    }
    if (diagonal) {
        for (int axis = 2; axis < 4; ++axis) {
            U occupiedLine = occupied & t.line[axis][square];
            unsigned key = unsigned((occupiedLine * 0x0101010101010101ULL) >> 57) & 63;
            result |= t.attack[axis][square][key];
        }
    }
    return result;
}
}
