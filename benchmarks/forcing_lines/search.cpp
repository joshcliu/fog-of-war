// Find an executable opponent script and evaluate shared defenses across private worlds.
#include "../../native/belief.cpp"
#include <map>
#include <set>
#include <optional>

namespace {
using Script = std::pair<std::string,std::string>;
bool same(Move a, Move b) { return a.from==b.from && a.to==b.to && a.promotion==b.promotion; }
bool legal(const State& board, Move move) {
    bool found=false;
    moves(board,board.turn,[&](Move m){found |= same(m,move);});
    return found;
}

// +1 is an attacker win, -1 a defender win/draw, 0 is ongoing.
int ending(const State& b,bool attacker) {
    if (!survived(b,!b.turn)) return b.turn==attacker ? 1 : -1;
    if (b.halfmove>=100) return -1;
    bool any=false;
    moves(b,b.turn,[&](Move){any=true;});
    if (!any) return b.turn==attacker ? -1 : 1;
    return 0;
}
bool checks(const State& b,bool victim) {
    const U king=b.colors[victim] & b.pieces[5];
    return king && attacked(b,__builtin_ctzll(king),!victim);
}

// The attacker has just given check. Can even a defender knowing this board escape?
bool no_escape(const State& checked,bool attacker) {
    if (!checks(checked,!attacker)) return false;
    const int done=ending(checked,attacker);
    if (done) return done==1;
    bool escapes=false;
    moves(checked,checked.turn,[&](Move response){
        if (!escapes) escapes=ending(::apply(checked,response),attacker)!=1;
    });
    return !escapes;
}

struct Witnesses {
    std::map<std::string,int> first_only;
    std::map<Script,int> two;
    long first_checks=0;
};

void discover(const State& after,bool attacker,Witnesses& found) {
    if (ending(after,attacker)) return;
    moves(after,attacker,[&](Move first){
        const State checked=::apply(after,first);
        if (!checks(checked,!attacker)) return;
        ++found.first_checks;
        const int done=ending(checked,attacker);
        if (done<0) return;
        std::vector<State> escapes;
        bool drawn=false;
        if (!done) moves(checked,!attacker,[&](Move defense){
            const State reply=::apply(checked,defense);
            const int terminal=ending(reply,attacker);
            if (terminal<0) drawn=true;
            if (!terminal) escapes.push_back(reply);
        });
        if (drawn) return;
        if (escapes.empty()) {
            ++found.first_only[uci(first)];
            return;
        }
        std::vector<Move> seconds;
        moves(escapes.front(),attacker,[&](Move second){
            if (no_escape(::apply(escapes.front(),second),attacker)) seconds.push_back(second);
        });
        for (size_t i=1;i<escapes.size() && !seconds.empty();++i) {
            const State& s=escapes[i];
            seconds.erase(std::remove_if(seconds.begin(),seconds.end(),[&](Move second){
                return !legal(s,second) || !no_escape(::apply(s,second),attacker);
            }),seconds.end());
        }
        for (auto second:seconds) ++found.two[{uci(first),uci(second)}];
    });
}

std::pair<Script,int> best(const Witnesses& f) {
    Script chosen;
    int mass=0;
    auto consider=[&](const Script& s,int n){
        if (n>mass || (n==mass && std::make_pair(!s.second.empty(),s)<std::make_pair(!chosen.second.empty(),chosen))) {
            mass=n;
            chosen=s;
        }
    };
    for (const auto& [first,n]:f.first_only) consider({first,""},n);
    for (const auto& [s,n]:f.two) {
        const auto also=f.first_only.find(s.first);
        consider(s,n+(also==f.first_only.end()?0:also->second));
    }
    return {chosen,mass};
}

struct DefenseClass {
    int size=0;
    std::map<std::string,std::pair<int,int>> choices; // number legal and number losing
};

struct Assessment {
    int direct=0, oracle=0, unconditional=0, checked=0;
    std::map<std::string,DefenseClass> groups;

    void add(const State& after,bool attacker,const Script& script) {
        const int start=ending(after,attacker);
        if (start==1) { ++direct; ++oracle; ++unconditional; }
        if (start || script.first.empty()) return;
        const Move first=parse_move(script.first);
        if (!legal(after,first)) return;
        const State checked_board=::apply(after,first);
        if (!checks(checked_board,!attacker)) return;
        const int done=ending(checked_board,attacker);
        if (done==1) { ++oracle; ++unconditional; }
        if (done) return;
        ++checked;
        auto& group=groups[observation(after,!attacker)+observation(checked_board,!attacker)];
        ++group.size;
        const auto second=script.second.empty()?std::nullopt:std::optional<Move>(parse_move(script.second));
        bool safe=false;
        moves(checked_board,!attacker,[&](Move defense){
            const State reply=::apply(checked_board,defense);
            const int terminal=ending(reply,attacker);
            bool lost=terminal==1;
            if (!terminal && second && legal(reply,*second))
                lost=no_escape(::apply(reply,*second),attacker);
            auto& entry=group.choices[uci(defense)];
            ++entry.first;
            entry.second+=lost;
            safe |= !lost;
        });
        if (!safe) ++oracle;
    }
    int shared() const {
        int result=unconditional;
        for (const auto& [view,group]:groups) {
            int least=group.size+1;
            for (const auto& [move,counts]:group.choices)
                if (counts.first==group.size) least=std::min(least,counts.second);
            if (least>group.size) throw std::domain_error("no shared legal defense");
            result+=least;
        }
        return result;
    }
};

State start(const char* fen,const char* view,Move own) {
    State s=from_fen(fen);
    if (observation(s,s.turn)!=view || !legal(s,own) || ending(s,!s.turn))
        throw std::domain_error("non-live or inconsistent root");
    return ::apply(s,own);
}
} // namespace

extern "C" int attack_support(const char* const* roots,int n,const char* view,const char* action_a,
                              const char* action_b,int* live) {
    try {
        initialize();
        for (int i=0;i<n;++i) {
            const auto board=from_fen(roots[i]);
            if (observation(board,board.turn)!=view || !legal(board,parse_move(action_a)) ||
                !legal(board,parse_move(action_b))) return -1;
            live[i]=ending(board,!board.turn)==0;
        }
        return 1;
    } catch(const std::exception&) { return -2; }
}

extern "C" int attack_search(const char* const* roots,int n,const char* view,const char* action,
                             char* first,char* second,int* stats) {
    try {
        initialize();
        Witnesses f;
        Move own=parse_move(action);
        for(int i=0;i<n;++i) {
            State after=start(roots[i],view,own);
            discover(after,after.turn,f);
        }
        auto [script,weight]=best(f);
        std::strcpy(first,script.first.c_str());
        std::strcpy(second,script.second.c_str());
        stats[0]=weight;stats[1]=f.first_only.size()+f.two.size();stats[2]=f.first_checks;
        return 1;
    } catch(const std::exception&) {return -1;}
}

extern "C" int attack_audit(const char* const* roots,int n,const char* view,const char* action,
                            const char* first,const char* second,int* stats) {
    try {
        initialize();
        Assessment a;
        Move own=parse_move(action);
        for(int i=0;i<n;++i) {
            State after=start(roots[i],view,own);
            a.add(after,after.turn,{first,second});
            if(i==31 || (n<32 && i==n-1)) stats[0]=a.direct;
        }
        stats[1]=a.direct;stats[2]=a.oracle;stats[3]=a.shared();
        stats[4]=a.checked;stats[5]=a.groups.size();
        return (a.direct<=a.oracle && a.oracle<=stats[3] && stats[3]<=n) ? 1 : -2;
    } catch(const std::exception&) {return -1;}
}
