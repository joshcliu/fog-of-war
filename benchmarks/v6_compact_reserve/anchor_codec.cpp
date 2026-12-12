#include "belief.cpp"
#include "packed.hpp"
#include "private_anchor.hpp"
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>

static bool read_state(std::ifstream& f, State& s) {
    if (f.peek() == EOF) return false;
    f.read(reinterpret_cast<char*>(s.pieces.data()), 48);
    f.read(reinterpret_cast<char*>(s.colors.data()), 16);
    for (auto* p : {&s.promoted,&s.rights}) f.read(reinterpret_cast<char*>(p),8);
    for (auto* p : {&s.halfmove,&s.fullmove,&s.ep}) f.read(reinterpret_cast<char*>(p),4);
    s.turn = f.get() != 0;
    if (!f) throw std::runtime_error("incomplete board");
    return true;
}

template<class F> double measure(F&& fn) {
    const auto start = Clock::now();
    fn();
    return std::chrono::duration<double>(Clock::now()-start).count();
}

static void compare(const std::vector<State>& source, bool side) {
    PrivateAnchorLayout layout(source.front(), side);
    std::vector<PrivateAnchorEntry> compact;
    std::vector<PackedBoard> ordinary;
    compact.reserve(source.size());
    ordinary.reserve(source.size());
    const double write_full = measure([&]{ for (const auto& s : source) ordinary.emplace_back(s); });
    const double write_small = measure([&]{ for (const auto& s : source) compact.push_back(layout.pack(s)); });
    for (size_t i=0; i<source.size(); ++i)
        if (!(layout.unpack(compact[i])==source[i]) || !(ordinary[i].board()==source[i]))
            throw std::runtime_error("board mismatch");
    std::vector<size_t> order(source.size());
    std::iota(order.begin(), order.end(), size_t(0));
    std::mt19937_64 rng(18977101);
    std::shuffle(order.begin(),order.end(),rng);
    U full = 0, small = 0;
    double read_full = measure([&]{ for (size_t i : order) full = 31*full + Hash{}(ordinary[i].board()); });
    double read_small = measure([&]{ for (size_t i : order) small = 31*small + Hash{}(layout.unpack(compact[i])); });
    if (full != small) throw std::runtime_error("scrambled access mismatch");
    std::cout << "{\"boards\":" << source.size() << ",\"oldBytes\":" << ordinary.capacity()*sizeof(PackedBoard)
              << ",\"newBytes\":" << compact.capacity()*sizeof(PrivateAnchorEntry)+sizeof(layout)
              << ",\"contextBytes\":" << sizeof(layout) << ",\"oldPackSeconds\":" << write_full
              << ",\"newPackSeconds\":" << write_small << ",\"oldDecodeHashSeconds\":" << read_full
              << ",\"newDecodeHashSeconds\":" << read_small << ",\"digest\":" << small << "}" << std::endl;
}

int main(int argc,char** argv) {
    try {
        initialize();
        if (argc==2 && std::string(argv[1])=="fixture") {
            int count=0;
            for (const auto& fen : {
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 99 700",
                "1r2k3/P7/8/8/1q~2Q~3/8/1p6/3K4 b - - 0 999",
                "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 140"}) {
                auto board=from_fen(fen);
                auto check=[&](const State& s){
                    for (bool side : {true,false}) {
                        PrivateAnchorLayout l(s,side);
                        if (!(l.unpack(l.pack(s))==s)) throw std::runtime_error("fixture");
                        ++count;
                    }
                };
                check(board);
                moves(board,board.turn,[&](Move move){check(apply(board,move));});
            }
            std::cout << count << std::endl;
            return 0;
        }
        if (argc!=3) throw std::runtime_error("color, canonical boards required");
        std::ifstream input(argv[2], std::ios::binary);
        if (!input) throw std::runtime_error("missing boards");
        State s;
        std::vector<State> cold;
        size_t n=0;
        while (read_state(input,s)) if (++n>262144) cold.push_back(s);
        if (cold.size()!=491520) throw std::runtime_error("incomplete cold anchor");
        compare(cold, std::string(argv[1])=="white");
        return 0;
    } catch (const std::exception& err) {std::cerr << err.what() << std::endl; return 1;}
}
