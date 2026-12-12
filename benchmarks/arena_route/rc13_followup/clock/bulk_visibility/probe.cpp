#include "belief.cpp"
#include <ctime>
#include <iomanip>
#include <iostream>
#include <map>

static void compare(const State& state) {
    for (bool side : {false, true}) {
        if (bulk_visible(state,side) != enumerated_visible(state,side))
            throw std::runtime_error("Visibility mismatch on " + to_fen(state));
    }
}

using Mask = U (*)(const State&,bool);
static std::pair<U,double> measure(const std::vector<State>& boards, Mask mask) {
    U hash = 1;
    const std::clock_t begin = std::clock();
    for (unsigned repeat = 0; repeat != 8; ++repeat) {
        for (const State& board : boards)
            for (bool side : {false, true})
                hash = (hash ^ mask(board,side)) * 1099511628211ULL;
    }
    return {hash, double(std::clock()-begin)/CLOCKS_PER_SEC};
}

int main() {
    initialize();
    std::map<int,std::vector<State>> groups;
    std::map<int,size_t> parents;
    std::string line;
    while (std::getline(std::cin,line)) {
        std::istringstream row(line);
        std::string field[4];
        for (auto& f : field)
            if (!std::getline(row,f,'\t')) throw std::runtime_error("Missing fixture field");
        const int group = std::stoi(field[0]);
        State parent = from_fen(field[1]);
        compare(parent);
        for (bool side : {false, true}) {
            if (observation(parent,side) != field[side ? 2 : 3])
                throw std::runtime_error("Referee mismatch on " + field[1]);
        }
        auto& boards = groups[group];
        ++parents[group];
        boards.push_back(parent);
        moves(parent,parent.turn,[&](Move m) {
            auto child = ::apply(parent,m);
            compare(child);
            boards.push_back(std::move(child));
        });
    }
    if (groups.size()!=13 || !groups.count(-1)) throw std::runtime_error("Incomplete corpus");
    for (const auto& entry : groups) {
        int group = entry.first;
        const auto& boards = entry.second;
        std::cout << group << ' ' << parents[group] << ' ' << boards.size();
        double stock=0.,fast=0.;
        U reference=0;
        for (int n=0; n<4; ++n) {
            bool bulk = (n==1 || n==2) != (group%2==0);
            auto result = measure(boards, bulk ? bulk_visible : enumerated_visible);
            if (n && result.first!=reference) throw std::runtime_error("Benchmark checksum mismatch");
            reference=result.first;
            (bulk ? fast : stock) += result.second;
        }
        std::cout << ' ' << std::setprecision(12) << stock << ' ' << fast << ' ' << reference << '\n';
    }
}
