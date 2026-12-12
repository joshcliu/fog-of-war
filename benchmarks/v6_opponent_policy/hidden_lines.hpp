// Use only the observer's moves and views to enumerate short hidden opening histories.
#include <cmath>
#include <map>
#include <iomanip>
#include <iostream>
#include <numeric>
#include "belief.cpp"

namespace hidden_lines {
using Counts = std::map<std::string, int>;
using Book = std::map<std::string, Counts>;
struct Path {
    State board;
    std::string opponent_history;
    double prior = 1, modeled = 1;
};
inline Book load_book(const char* data) {
    Book book;
    std::istringstream input(data);
    std::string line;
    while (std::getline(input, line)) {
        if (line.empty()) continue;
        std::istringstream row(line);
        std::string key, token;
        size_t events;
        if (!(row >> key >> events)) throw std::runtime_error("malformed history");
        for (size_t i=0; i<events; ++i) {
            if (!(row >> token)) throw std::runtime_error("missing private event");
            key += " " + token;
        }
        Counts counts;
        int n;
        while (row >> token >> n) {
            if (n < 0 || !counts.emplace(token,n).second) throw std::runtime_error("bad move count");
        }
        if (counts.empty() || !book.emplace(key,counts).second) throw std::runtime_error("bad history");
    }
    return book;
}
inline std::vector<Move> menu(const State& b) {
    std::vector<Move> legal;
    moves(b,b.turn,[&](Move m){legal.push_back(m);});
    return legal;
}
inline bool ongoing(const State& board) {
    bool any = false, king_capture = false;
    moves(board,board.turn,[&](Move m) {
        any = true;
        if ((board.pieces[5] & board.colors[!board.turn]) & bit(m.to)) king_capture=true;
    });
    return any && !king_capture; // The first five plies cannot reach a repetition or 50-move draw.
}
inline std::vector<Path> advance(const std::vector<Path>& paths, bool side, const std::string& own,
                                 const std::string& view, const Book& book) {
    std::vector<Path> next;
    Evidence evidence(view,side);
    for (const Path& path : paths) {
        bool ours=path.board.turn==side;
        if (ours != (own!="-")) throw std::runtime_error("own-action/seat mismatch");
        const auto legal=menu(path.board);
        auto entry=book.find(path.opponent_history);
        bool known=!ours && entry!=book.end();
        int support=0;
        if (known) {
            if (entry->second.size()!=legal.size()) throw std::runtime_error("opponent menu mismatch");
            for (auto move:legal) support+=entry->second.at(uci(move));
            if (support<8) throw std::runtime_error("insufficient examples");
        }
        for (auto move:legal) {
            std::string action=uci(move);
            if (ours && action!=own) continue;
            auto after=::apply(path.board,move);
            if (!evidence.matches(after) || !ongoing(after)) continue;
            auto history=path.opponent_history;
            if (!ours) history+=" a:"+action;
            history+=" o:"+observation(after,!side);
            const double uniform=ours?1.:1./legal.size();
            const double probability=known?(.2*uniform+.8*entry->second.at(action)/support):uniform;
            next.push_back({after,std::move(history),path.prior*uniform,path.modeled*probability});
        }
    }
    if (next.empty()) throw std::runtime_error("empty compatible support");
    return next;
}
inline std::vector<Path> start(bool side) {
    auto board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    return {{board,std::string(side?"black":"white")+" o:"+observation(board,!side)}};
}
}
