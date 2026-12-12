// Reuse the sealed prototype's move generator, exact visibility filter and single-piece maps.
#define main sighting_rollback_reference_entry
#include "sighting_recovery.cpp"
#undef main

namespace full_history {
using namespace recovery;
constexpr int width=512, horizon=12, targets_per_ply=6;

struct Guide {
    std::vector<std::vector<Map>> at;
    int landmarks=0;
    explicit Guide(const Facts& facts,bool enabled) : at(facts.views.size()) {
        if(!enabled) return;
        for(int t=1;t<int(facts.views.size());++t) {
            std::vector<std::pair<int,int>> revealed;
            for(int s=0;s<64;++s) {
                char c=facts.views[t][s];
                if(enemy(c,facts.hero) && facts.views[t-1][s]!=c) revealed.emplace_back(-piece(c),s);
            }
            std::sort(revealed.begin(),revealed.end());
            for(auto [negative_kind,s]:revealed) {
                int first=std::max(0,t-horizon);
                while(first<t && int(at[first].size())>=targets_per_ply) ++first;
                if(first==t) continue;
                Facts window{};
                window.hero=facts.hero;
                window.views.assign(facts.views.begin()+first,facts.views.begin()+t+1);
                window.actions.assign(facts.actions.begin()+first,facts.actions.begin()+t);
                auto maps=backwards(window,{t-first,s,-negative_kind,false});
                ++landmarks;
                for(int j=first;j<t;++j) {
                    if(int(at[j].size())<targets_per_ply) at[j].push_back(std::move(maps[j-first]));
                }
            }
        }
    }
    int score(const State& state,int ply,bool enemy_side) const {
        int sum=0;
        for(const auto& target:at[ply]) sum+=distance(state,target,enemy_side);
        return sum;
    }
};
struct History {
    State key;
    int parent,root;
    Move move;
};
struct Candidate {
    State board;
    int parent,rank;
    size_t tie;
    Move move;
};

bool third_visit(const std::vector<History>& history,int node,const State& key,int reversible) {
    int visits=0;
    while(node>=0 && reversible-->0) {
        const auto& h=history[node];
        if(h.key==key && ++visits==2) return true;
        node=h.parent;
    }
    return false;
}

void retain(std::vector<Candidate>& v,int limit,bool guided) {
    if(int(v.size())<=limit) return;
    auto hashed=[](const Candidate& a,const Candidate& b){return a.tie<b.tie;};
    auto reserved=v.begin();
    if(guided) {
        reserved+=limit/4;
        std::partial_sort(v.begin(),reserved,v.end(),hashed);
    }
    auto ranked=[&](const Candidate& a,const Candidate& b){return a.rank==b.rank?hashed(a,b):a.rank<b.rank;};
    std::partial_sort(reserved,v.begin()+limit,v.end(),ranked);
    v.resize(limit);
}

void search(const Facts& f,bool guided,double seconds,U seed) {
    auto started=Clock::now();
    auto elapsed=[&](){return std::chrono::duration<double>(Clock::now()-started).count();};
    Guide guide(f,guided);
    std::vector<History> history;
    std::vector<std::pair<State,int>> frontier;
    for(size_t i=0;i<f.roots.size();++i) {
        const State& b=f.roots[i];
        if(!f.observations[0].matches(b)) throw std::runtime_error("unverified starting view");
        int parent=-1;
        for(const State& key:f.earlier[i]) {
            history.push_back({key,parent,int(i),{-1,-1}});
            parent=int(history.size())-1;
        }
        auto key=repetition_position(b);
        if(!still_playing(b)||third_visit(history,parent,key,b.halfmove)) continue;
        history.push_back({key,parent,int(i),{-1,-1}});
        frontier.emplace_back(b,int(history.size())-1);
    }
    std::vector<Candidate> answers;
    int touched=0,depth=0,truncated=0,discriminating=0;
    bool expired=false;
    double first=-1.;
    for(int i=0;i<int(f.actions.size())&&!frontier.empty();++i) {
        std::vector<Candidate> candidates;
        std::unordered_set<State,Hash> seen;
        for(const auto& source:frontier) {
            const State& b=source.first;
            const int idx=source.second;
            if(elapsed()>=seconds) {expired=true;break;}
            if ((b.turn==f.hero)!=(f.actions[i]!="-")) throw std::runtime_error("bad turn");
            children(b,f.actions[i],[&](Move move,const State& next){
                ++touched;
                if(!f.observations[i+1].matches(next) || !still_playing(next)) return;
                if(third_visit(history,idx,repetition_position(next),next.halfmove) || !seen.insert(next).second) return;
                if(i+1==int(f.actions.size()) && first<0.) first=elapsed();
                candidates.push_back({next,idx,guide.score(next,i+1,!f.hero),Hash{}(next)^seed,move});
            });
        }
        ++depth;
        bool endpoint=depth==int(f.actions.size()),active=!guide.at[depth].empty();
        int limit=endpoint?maximum_roots:width;
        if(int(candidates.size())>limit) {
            ++truncated;
            if(active && std::any_of(candidates.begin()+1,candidates.end(),[&](const Candidate& n){
                return n.rank!=candidates.front().rank;
            })) ++discriminating;
        }
        retain(candidates,limit,active);
        if(endpoint) {answers=std::move(candidates);break;}
        if(expired) break;
        frontier.clear();
        for(const auto& n:candidates) {
            history.push_back({repetition_position(n.board),n.parent,history[n.parent].root,n.move});
            frontier.emplace_back(n.board,int(history.size())-1);
        }
    }
    std::cout<<elapsed()<<" "<<touched<<" "<<depth<<" "<<expired<<" -1 -1 -1 0 "<<answers.size()<<" "
             <<first<<" "<<truncated<<" "<<discriminating<<"\n";
    for(const auto& n:answers) {
        std::vector<Move> reversed{n.move};
        int idx=n.parent;
        while(history[idx].move.from>=0) {
            reversed.push_back(history[idx].move);idx=history[idx].parent;
        }
        std::cout<<history[idx].root<<" "<<to_fen(n.board);
        for(auto it=reversed.rbegin();it!=reversed.rend();++it) std::cout<<" "<<uci(*it);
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
           nsteps<1||nsteps>1200||nroots<1||nroots>32||nrecent) throw std::runtime_error("invalid full history");
        f.hero=side!=0;
        for(int i=0;i<=nsteps;++i) {
            std::string view;std::cin>>view;f.views.push_back(view);f.observations.emplace_back(view,f.hero);
        }
        for(int i=0;i<nsteps;++i) {std::string move;std::cin>>move;f.actions.push_back(move);}
        std::string line;std::getline(std::cin,line);
        for(int i=0;i<nroots;++i) {
            if(!std::getline(std::cin,line)) throw std::runtime_error("missing root");
            f.roots.push_back(from_fen(line));
        }
        for(int i=0;i<nroots;++i) {
            if(!std::getline(std::cin,line)) throw std::runtime_error("missing history size");
            int count=std::stoi(line);
            if(count<0||count>1200) throw std::runtime_error("bad history size");
            f.earlier.emplace_back();
            for(int j=0;j<count;++j) {
                if(!std::getline(std::cin,line)) throw std::runtime_error("incomplete history");
                f.earlier.back().push_back(repetition_position(from_fen(line)));
            }
        }
        full_history::search(f,guided,seconds,seed);
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
