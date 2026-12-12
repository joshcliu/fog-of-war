// Isolated official-rule transitions for a private-history advisory.
// Arena convention: the player who just moved loses if its king is capturable.
// Merely threatening the opponent's king still permits that opponent to escape.
#include "../../native/belief.cpp"
#include "../../native/knowledge.hpp"
#include <map>

struct Mass {
    std::string label;
    std::array<double,3> mass{-INFINITY,-INFINITY,-INFINITY};
    size_t paths=0;
};

double addlog(double x,double y) {
    if(x==-INFINITY)return y;if(y==-INFINITY)return x;
    double top=std::max(x,y);return top+std::log1p(std::exp(-std::abs(x-y)));
}

bool ended(const State& s) {
    U previous_mover_king=s.pieces[5]&s.colors[!s.turn];
    if (!previous_mover_king || attacked(s,__builtin_ctzll(previous_mover_king),s.turn)) return true;
    if (s.halfmove>=100) return true;
    return obscuro::actions(s).empty();
}

std::string canonical(State s) {
    bool usable=false;
    if (s.ep>=0) for (auto m:obscuro::actions(s))
        usable |= s.kind(m.from)==0 && m.to==s.ep && !(s.occupied()&bit(m.to)) && m.from%8!=m.to%8;
    if (!usable) s.ep=-1;
    return to_fen(s);
}

int main() {
    initialize(); std::cout<<std::setprecision(17);
    const auto begin=Clock::now();
    try {
        std::string line; if (!std::getline(std::cin,line)) throw std::runtime_error("Missing header");
        std::istringstream header(line); std::string mode,view,own;int color;double seconds;
        if (!(header>>mode>>color>>seconds>>view>>own) || (color!=0&&color!=1) ||
            (mode!="own"&&mode!="opponent") || !std::isfinite(seconds) || seconds<=0 || seconds>60)
            throw std::runtime_error("Invalid header");
        const bool side=color; Evidence evidence(view,side);
        auto expired=[&](){return std::chrono::duration<double>(Clock::now()-begin).count()>=seconds;};
        auto unavailable=[&](const char* why){std::cout<<"{\"supported\":false,\"reason\":"<<obscuro::quote(why)<<"}\n";};
        std::vector<std::pair<State,double>> parents;double incoming=-INFINITY,active=-INFINITY;size_t removed=0;
        std::unordered_set<State,Hash> distinct;
        while (std::getline(std::cin,line)) {
            if (expired()) {unavailable("deadline reading parents");return 0;}
            auto tab=line.find('\t');if (tab==std::string::npos) throw std::runtime_error("Missing parent weight");
            double weight=std::stod(line.substr(0,tab));State board=from_fen(line.substr(tab+1));
            if (!std::isfinite(weight)||weight>1e-9 || !evidence.matches(board) ||
                (board.turn==side)!=(mode=="own") || !distinct.insert(board).second)
                throw std::runtime_error("Invalid or duplicate private parent");
            incoming=addlog(incoming,weight);
            if (distinct.size()>4096) throw std::runtime_error("Parent cap exceeded");
            if (ended(board)) {removed++;continue;}
            parents.emplace_back(board,weight);active=addlog(active,weight);
        }
        if (std::abs(incoming)>1e-8) throw std::runtime_error("Incoming log weights not normalized");
        if (parents.empty()) {unavailable("no continuing parent");return 0;}
        std::map<std::string,Mass> states;size_t transitions=0;
        for (const auto& parent:parents) {
            if (expired()) {unavailable("deadline before transition batch");return 0;}
            const auto& board=parent.first;auto legal=obscuro::actions(board);
            std::vector<Move> list;obscuro::Vec probabilities;
            if (mode=="own") {
                auto it=std::find_if(legal.begin(),legal.end(),[&](Move m){return uci(m)==own;});
                if (it==legal.end()) throw std::runtime_error("Own move is not privately legal");
                list.push_back(*it);probabilities.push_back(1.);
            } else {
                if (own!="-") throw std::runtime_error("Opponent action must be unknown");
                list=legal;probabilities=obscuro::opponent_policy(board,list);
            }
            for (size_t i=0;i<list.size();i++) {
                if (expired()) {unavailable("deadline during transitions");return 0;}
                State child=::apply(board,list[i]);auto fen=canonical(child);
                std::string label=ended(child)?"END":observation(child,side);
                auto [it,inserted]=states.try_emplace(fen);
                auto& entry=it->second;
                if (inserted) entry.label=label;
                else if (entry.label!=label) throw std::runtime_error("Transposition label mismatch");
                entry.mass[0]=addlog(entry.mass[0],parent.second-active+std::log(probabilities[i]));
                entry.mass[1]=addlog(entry.mass[1],std::log(probabilities[i])-std::log(double(parents.size())));
                entry.mass[2]=addlog(entry.mass[2],-std::log(double(parents.size()*list.size())));
                entry.paths++;transitions++;
                if (states.size()>262144) {unavailable("transient successor cap exceeded");return 0;}
            }
        }
        std::array<double,3> total{-INFINITY,-INFINITY,-INFINITY}; std::ostringstream result;
        result<<std::setprecision(17)<<"{\"supported\":true,\"removedTerminalParents\":"<<removed
              <<",\"parentWorlds\":"<<parents.size()<<",\"transitions\":"<<transitions<<",\"states\":[";
        bool first=true;
        for (const auto& [fen,s]:states) {
            if (expired()) {unavailable("deadline serializing transitions");return 0;}
            if (!first) result<<',';first=false;
            result<<"{\"fen\":"<<obscuro::quote(fen)<<",\"label\":"<<obscuro::quote(s.label)
                <<",\"logMass\":["<<s.mass[0]<<','<<s.mass[1]<<','<<s.mass[2]<<"],\"paths\":"<<s.paths<<'}';
            for(size_t k=0;k<3;k++)total[k]=addlog(total[k],s.mass[k]);
        }
        for(double t:total)if(std::abs(t)>1e-9)throw std::runtime_error("Transition mass not conserved");
        result<<"]}";
        if (expired()) {unavailable("deadline before publication");return 0;}
        std::cout<<result.str()<<'\n';
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
