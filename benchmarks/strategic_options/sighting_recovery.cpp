// Replay only a player's private transcript. An observed enemy piece can rank earlier paths.
#include "../../native/belief.cpp"
#include <iostream>
#include <map>
#include <optional>

namespace recovery {
constexpr int beam_size = 192;
constexpr int maximum_roots = 32;
constexpr int unknown_distance = 1000;

struct Facts {
    std::vector<std::string> views, actions;
    std::vector<Evidence> observations;
    std::vector<State> roots, probe;
    std::vector<std::vector<State>> earlier;
    bool hero;
    int probe_ply;
};
struct Landmark {
    int ply = -1, square = -1, piece = -1;
    bool contradiction = false;
};
struct Node {
    State board;
    int ancestor;
    std::vector<std::string> actions;
    std::vector<State> repetition;
    int distance = unknown_distance;
    size_t tie = 0;
};

State repetition_position(State s) {
    // The referee distinguishes an en-passant square only when a pseudo-legal capture exists.
    if (s.ep >= 0) {
        U captors = pawns[!s.turn][s.ep] & s.pieces[0] & s.colors[s.turn];
        if (!captors) s.ep = -1;
    }
    s.halfmove = 0; s.fullmove = 1; s.promoted = 0;
    return s;
}

bool still_playing(const State& s) {
    if (!survived(s,!s.turn) || s.halfmove >= 100) return false;
    bool any = false;
    moves(s,s.turn,[&](Move){any = true;});
    return any;
}

template<class F> void children(const State& b,const std::string& own,F consume) {
    moves(b,b.turn,[&](Move m){
        if (own == "-" || uci(m) == own) consume(m,::apply(b,m));
    });
}

bool enemy(char c,bool hero) {
    return hero ? (c >= 'a' && c <= 'z') : (c >= 'A' && c <= 'Z');
}
int piece(char c) {
    return int(std::strchr(symbols, std::tolower(static_cast<unsigned char>(c))) - symbols);
}

Landmark landmark(const Facts& f) {
    auto panel = f.probe;
    for (int i=f.probe_ply; i >= 0 && i<int(f.actions.size()) && !panel.empty(); ++i) {
        std::vector<State> next;
        std::array<int,64> misses{};
        int closest=65;
        for (const State& b : panel) {
            if (!still_playing(b)) continue;
            children(b,f.actions[i],[&](Move,const State& child){
                if (!still_playing(child)) return;
                if (f.observations[i+1].matches(child)) {next.push_back(child); return;}
                if (!next.empty()) return;
                auto predicted = observation(child,f.hero);
                int errors = 0;
                for(int j=0;j<64;++j) errors += predicted[j] != f.views[i+1][j];
                if (errors > closest) return;
                if (errors < closest) {misses.fill(0); closest=errors;}
                for(int j=0;j<64;++j)
                    if (enemy(f.views[i+1][j],f.hero) && predicted[j] != f.views[i+1][j]) ++misses[j];
            });
        }
        if (next.empty()) {
            int s=int(std::max_element(misses.begin(),misses.end()) - misses.begin());
            if (misses[s]) return {i+1,s,piece(f.views[i+1][s]),true};
            break;
        }
        panel=std::move(next);
    }
    for (int i=std::max(1,f.probe_ply+1);i<int(f.views.size());++i) {
        int chosen=-1, kind=-1;
        for(int j=0;j<64;++j) {
            char c=f.views[i][j];
            if (enemy(c,f.hero) && c!=f.views[i-1][j] && piece(c)>kind) {chosen=j;kind=piece(c);}
        }
        if (chosen>=0) return {i,chosen,kind,false};
    }
    return {};
}

// Optimistic paths of a single enemy piece. Blockers, other hidden pieces and move
// likelihood are omitted here. Every actual replay child still obeys the complete rules.
U destinations(int kind,int from,bool white) {
    if(kind==0) {
        const int step=white?8:-8, dest=from+step;
        U out=pawns[white][from];
        if(dest>=0 && dest<64) out |= bit(dest);
        if(from/8==(white?1:6)) out |= bit(from+2*step);
        return out;
    }
    if(kind==1) return knights[from];
    int home=white?0:56;
    if(kind==5) return kings[from] | (from==home+4 ? bit(home+2)|bit(home+6) : 0);
    // Rook movement while castling is included in its ordinary rank motion.
    return slides(from,0,kind!=3,kind!=2);
}
using Map=std::array<std::array<int,64>,6>;
std::vector<Map> backwards(const Facts& f,Landmark target) {
    if(target.ply<0) return {};
    std::vector<Map> maps(target.ply+1);
    for(auto& map:maps) for(auto& from:map) from.fill(unknown_distance);
    maps.back()[target.piece][target.square]=0;
    bool white=!f.hero;
    for(int i=target.ply-1;i>=0;--i) {
        bool enemy_turn=f.actions[i]=="-";
        for(int p=0;p<6;++p) for(int s=0;s<64;++s) {
            char visible=f.views[i][s], symbol=white?char(symbols[p]-'a'+'A'):symbols[p];
            if(visible!='?' && visible!=symbol) continue;
            int best=maps[i+1][p][s];
            if(enemy_turn) {
                U dest=destinations(p,s,white);
                while(dest) {
                    int t=pop(dest);
                    if(p==0 && t/8==(white?7:0)) {
                        for(int promotion=1;promotion<=4;++promotion)
                            best=std::min(best,1+maps[i+1][promotion][t]);
                    } else best=std::min(best,1+maps[i+1][p][t]);
                }
            }
            maps[i][p][s]=best;
        }
    }
    return maps;
}

int distance(const State& s,const Map& weights,bool side) {
    int result=unknown_distance;
    for(int p=0;p<6;++p) {
        U possible=s.pieces[p]&s.colors[side];
        while(possible) result=std::min(result,weights[p][pop(possible)]);
    }
    return result;
}

void select(std::vector<Node>& nodes,int limit,bool guided) {
    auto hashed=[](const Node& a,const Node& b){return a.tie<b.tie;};
    if(int(nodes.size())<=limit) return;
    if(guided) {
        auto ranked=[&](const Node& a,const Node& b){return a.distance!=b.distance?a.distance<b.distance:hashed(a,b);};
        auto reserve=nodes.begin()+limit/4;
        std::partial_sort(nodes.begin(),reserve,nodes.end(),hashed);
        std::partial_sort(reserve,nodes.begin()+limit,nodes.end(),ranked);
    } else std::partial_sort(nodes.begin(),nodes.begin()+limit,nodes.end(),hashed);
    nodes.resize(limit);
}

void run(const Facts& f,bool guided,double seconds,U seed) {
    const auto start=Clock::now();
    auto elapsed=[&](){return std::chrono::duration<double>(Clock::now()-start).count();};
    auto target=guided?landmark(f):Landmark{};
    auto maps=backwards(f,target);
    std::vector<Node> frontier;
    for(size_t i=0;i<f.roots.size();++i) {
        const State& b=f.roots[i];
        if (!f.observations.front().matches(b)) throw std::runtime_error("wrong checkpoint view");
        auto visits=f.earlier.at(i);
        auto key=repetition_position(b);
        if (still_playing(b) && std::count(visits.begin(),visits.end(),key)<2) {
            visits.push_back(key);
            frontier.push_back({b,int(i),{},std::move(visits)});
        }
    }
    int visited=0, depth=0, truncated=0, discriminating=0; bool stopped=false;
    double first=-1.;
    for(size_t i=0;i<f.actions.size() && !frontier.empty();++i) {
        std::vector<Node> next;
        std::unordered_set<State,Hash> seen;
        for(const Node& parent:frontier) {
            if(elapsed()>=seconds) {stopped=true;break;}
            if ((parent.board.turn==f.hero) != (f.actions[i]!="-")) throw std::runtime_error("unexpected own turn");
            children(parent.board,f.actions[i],[&](Move m,const State& b){
                ++visited;
                if(!f.observations[i+1].matches(b) || !still_playing(b)) return;
                auto key=repetition_position(b);
                if(std::count(parent.repetition.begin(),parent.repetition.end(),key)>=2 || !seen.insert(b).second) return;
                if(i+1==f.actions.size() && first<0) first=elapsed();
                Node child=parent;
                child.board=b;child.actions.push_back(uci(m));child.repetition.push_back(key);
                child.tie=Hash{}(b)^seed;
                child.distance=i+1<maps.size()?distance(b,maps[i+1],!f.hero):unknown_distance;
                next.push_back(std::move(child));
            });
        }
        ++depth;
        int limit=i+1==f.actions.size()?maximum_roots:beam_size;
        if(int(next.size())>limit) {
            ++truncated;
            if(i+1<maps.size() && std::any_of(next.begin()+1,next.end(),[&](const Node& n){
                return n.distance!=next.front().distance;
            })) ++discriminating;
        }
        select(next,limit,i+1<maps.size());
        frontier=std::move(next);
        if(stopped) break;
    }
    if(depth!=int(f.actions.size())) frontier.clear();
    std::cout<<elapsed()<<" "<<visited<<" "<<depth<<" "<<stopped<<" "<<target.ply<<" "<<target.square<<" "
             <<target.piece<<" "<<target.contradiction<<" "<<frontier.size()<<" "<<first<<" "<<truncated<<" "<<discriminating<<"\n";
    for(const Node& n:frontier) {
        std::cout<<n.ancestor<<" "<<to_fen(n.board);
        for(const auto& m:n.actions) std::cout<<" "<<m;
        std::cout<<"\n";
    }
}
}

int main() {
    using namespace recovery;
    try {
        initialize();
        int side,guided,nsteps,nroots,nrecent; U seed; double seconds;
        Facts f{};
        if(!(std::cin>>side>>guided>>seconds>>seed>>nsteps>>nroots>>nrecent>>f.probe_ply) ||
           nsteps<1 || nsteps>12 || nroots<1 || nroots>32 || nrecent<0 || nrecent>32 ||
           (nrecent && f.probe_ply!=nsteps-2)) throw std::runtime_error("bad search input");
        f.hero=side!=0;
        for(int i=0;i<=nsteps;++i) {
            std::string view;std::cin>>view;f.views.push_back(view);f.observations.emplace_back(view,f.hero);
        }
        for(int i=0;i<nsteps;++i) {std::string action;std::cin>>action;f.actions.push_back(action);}
        std::string line;std::getline(std::cin,line);
        for(int i=0;i<nroots+nrecent;++i) {
            if(!std::getline(std::cin,line)) throw std::runtime_error("incomplete checkpoint");
            (i<nroots?f.roots:f.probe).push_back(from_fen(line));
        }
        for(int i=0;i<nroots;++i) {
            if(!std::getline(std::cin,line)) throw std::runtime_error("missing repetition count");
            int count=std::stoi(line);
            if(count<0 || count>16) throw std::runtime_error("bad suffix history length");
            f.earlier.emplace_back();
            for(int j=0;j<count;++j) {
                if(!std::getline(std::cin,line)) throw std::runtime_error("incomplete repetition history");
                f.earlier.back().push_back(repetition_position(from_fen(line)));
            }
        }
        run(f,guided,seconds,seed);
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
