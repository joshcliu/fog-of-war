// Both actors see only their simulated private observations and legal moves.
#include "belief.cpp"
#include "adaptive.hpp"
#include <iomanip>
#include <iostream>

using namespace obscuro;

struct Simulation {
    double points = .5;
    bool reached_terminal = false;
    std::vector<std::string> path;
};

uint64_t stream_seed(const std::string& fen, const std::string& a, const std::string& b, int repeat) {
    uint64_t hash = 1469598103934665603ULL;
    for (auto c : fen + "|" + std::min(a,b) + "|" + std::max(a,b) + "|" + std::to_string(repeat))
        hash = (hash ^ static_cast<unsigned char>(c)) * 1099511628211ULL;
    return hash;
}

Simulation run(State board, std::string first, uint64_t seed, bool record) {
    Simulation result;
    RNG rng(seed);
    const bool me = board.turn;
    std::array<std::string,2> before;
    std::array<int,2> last{{-1,-1}};
    std::unordered_map<State,int,Hash> repetitions;
    for (int ply=0; ply<=96; ++ply) {
        const auto value = terminal(board);
        const int occurrences = ++repetitions[repetition_key(board)];
        if (value || occurrences >= 3) {
            // The referee tests king capture first; a repeated otherwise live position draws.
            result.points = value ? (.5 + .5 * (*value) * (me ? 1 : -1)) : .5;
            result.reached_terminal = true;
            return result;
        }
        if (ply == 96) break;
        const bool actor = board.turn;
        const std::array<std::string,2> seen{{observation(board,false),observation(board,true)}};
        const auto menu = actions(board);
        Move move;
        if (ply==0) {
            auto chosen = std::find_if(menu.begin(),menu.end(),[&](Move m) { return uci(m)==first; });
            if (chosen==menu.end()) throw std::runtime_error("illegal first action on private root");
            move = *chosen;
        } else {
            const Vec p = reply_probabilities(seen[actor],before[actor],last[actor],actor,menu);
            move = menu.at(draw(p,rng));
        }
        if (record) result.path.push_back(uci(move));
        before = seen;
        last[actor] = move.to;
        board = ::apply(board,move);
    }
    return result;
}

int main() {
    try {
        initialize();
        std::string header;
        while (std::getline(std::cin,header)) {
            std::istringstream fields(header);
            std::string a,b;
            size_t count;
            if (!(fields>>a>>b>>count) || count==0 || count>12) return 2;
            double started=now(), mass=0., terminal_mass=0.;
            std::array<double,2> scores{}, halves{};
            size_t terminals=0;
            std::string samples="[";
            for (size_t i=0; i<count; ++i) {
                std::string line,fen;
                if (!std::getline(std::cin,line)) throw std::runtime_error("missing root");
                std::istringstream input(line);
                double w;
                if (!(input>>w) || w<=0) throw std::runtime_error("invalid root weight");
                std::getline(input>>std::ws,fen);
                State board=from_fen(fen);
                mass+=w;
                for (int r=0; r<8; ++r) {
                    const uint64_t seed=stream_seed(fen,a,b,r);
                    const bool sample=i==0 && r==0;
                    std::array<double,2> points{};
                    for (int arm=0; arm<2; ++arm) {
                        auto s=run(board,arm?b:a,seed,sample);
                        points[arm]=s.points;
                        scores[arm]+=w*s.points/8.;
                        terminals+=s.reached_terminal;
                        terminal_mass+=w*int(s.reached_terminal)/16.;
                        if (sample) {
                            if(samples.size()>1) samples+=",";
                            samples+="{\"fen\":"+quote(fen)+",\"points\":"+number(s.points)+
                                ",\"terminal\":"+(s.reached_terminal?"true":"false")+",\"moves\":[";
                            for(size_t j=0;j<s.path.size();++j) samples+=(j?",":"")+quote(s.path[j]);
                            samples+="]}";
                        }
                    }
                    halves[r%2]+=w*(points[1]-points[0])/4.;
                }
            }
            if(std::abs(mass-1.)>1e-8) throw std::runtime_error("root weights must sum to one");
            Metrics m;
            m.set("a",scores[0]);m.set("b",scores[1]);m.set("evenGain",halves[0]);m.set("oddGain",halves[1]);
            m.set("simulations",16*count);m.set("terminal",terminals);m.set("weightedTerminalFraction",terminal_mass);
            m.set("seconds",now()-started);m.fields["samples"]=samples+"]";
            std::cout<<m.json()<<std::endl;
        }
    } catch(const std::exception& e) { std::cerr<<e.what()<<std::endl;return 1; }
}
