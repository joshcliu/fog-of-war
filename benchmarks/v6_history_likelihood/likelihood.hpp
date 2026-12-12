// Include after the native FoW rules. All observer inputs are private.
#pragma once
#include <cmath>
#include <fstream>
#include <map>

namespace fog_likelihood {
using Weights = std::map<std::string,double>;
using Policy = std::map<std::string,Weights>;

struct Transcript {
    std::string last;
    std::string full;
};

inline std::string view_key(bool side, const std::string& view) {
    return std::string(side ? "w|v:" : "b|v:") + view;
}

inline Policy load_policy(const std::string& name) {
    std::ifstream input(name);
    if (!input) throw std::runtime_error("Missing opponent policy");
    Policy policy;
    std::string key, move;
    double weight;
    while (input >> key >> move >> weight) {
        if (!(weight>0. && weight<=1.0000001) || !policy[key].emplace(move,weight).second)
            throw std::runtime_error("Invalid or duplicate policy row");
    }
    if (!input.eof() || policy.empty()) throw std::runtime_error("Malformed or empty policy");
    for (const auto& cell:policy) {
        double total=0.;
        for (const auto& entry:cell.second) total+=entry.second;
        if (std::abs(total-1.)>1e-8) throw std::runtime_error("Policy mass mismatch");
    }
    return policy;
}

struct Path {
    State board;
    Transcript opponent;
    double mass;
};

struct Estimate {
    Weights boards;
    size_t paths=0, fullHits=0, viewHits=0;
};

// key is the focal player's actual sequence of views and committed own actions.
inline Estimate infer(const Policy& policy, const std::string& key, bool use_history) {
    Estimate result;
    bool me=key.at(0)=='w', other=!me;
    State initial=Pool(me,1).states.front();
    std::string first=observation(initial,other);
    std::vector<Path> paths={{initial,{first,std::string(other?"w|o:":"b|o:")+first},1.}};
    std::istringstream events(key.substr(2));
    std::string event, own;
    bool started=false;
    while (std::getline(events,event,'|')) {
        if (event.rfind("a:",0)==0) {
            if (!own.empty()) throw std::runtime_error("Two consecutive actions");
            own=event.substr(2);
            continue;
        }
        if (event.rfind("o:",0)!=0) throw std::runtime_error("Invalid private transcript");
        auto view=event.substr(2);
        if (!started) {
            if (view!=observation(initial,me)) throw std::runtime_error("Incorrect initial view");
            started=true;
            continue;
        }
        Evidence evidence(view,me);
        std::vector<Path> next;
        for (const auto& path:paths) {
            bool hidden=path.board.turn==other;
            if (hidden!=own.empty()) throw std::runtime_error("Move/view phase mismatch");
            std::vector<Move> menu;
            moves(path.board,path.board.turn,[&](Move m){menu.push_back(m);});
            auto cell=policy.end();
            double legal_mass=0.;
            if (hidden) {
                if (use_history) cell=policy.find(path.opponent.full);
                if (cell!=policy.end()) ++result.fullHits;
                else {
                    cell=policy.find(view_key(other,path.opponent.last));
                    if (cell!=policy.end()) ++result.viewHits;
                }
                if (cell!=policy.end()) {
                    for (auto m:menu) {
                        auto value=cell->second.find(uci(m));
                        if (value!=cell->second.end()) legal_mass+=value->second;
                    }
                }
            }
            for (auto move:menu) {
                std::string action=uci(move);
                if (!hidden && action!=own) continue;
                auto board=apply(path.board,move);
                if (!survived(board,path.board.turn) || board.halfmove>=100 || !evidence.matches(board)) continue;
                double mass=path.mass;
                if (hidden) {
                    double p=1./menu.size();
                    if (legal_mass>0.) {
                        auto entry=cell->second.find(action);
                        double learned=entry==cell->second.end()?0.:entry->second/legal_mass;
                        p=.1*p+.9*learned;
                    }
                    mass*=p;
                }
                auto seen=observation(board,other);
                auto history=path.opponent.full;
                if (hidden) history+="|a:"+action;
                history+="|o:"+seen;
                next.push_back({board,{std::move(seen),std::move(history)},mass});
            }
        }
        own.clear();
        paths.swap(next);
    }
    if (!own.empty() || paths.empty()) throw std::runtime_error("No complete paths");
    double total=0.;
    for (const auto& path:paths) {
        result.boards[to_fen(path.board)]+=path.mass;
        total+=path.mass;
    }
    for (auto& entry:result.boards) entry.second/=total;
    result.paths=paths.size();
    return result;
}
}

