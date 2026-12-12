#include "belief.cpp"
#include "runtime.hpp"
#include <map>
#include <set>

using Counts = std::unordered_map<State, int, Hash>;
using Actions = std::set<std::string>;
enum class Result { playing, win, other };

static std::vector<Move> menu(const State& board) {
    std::vector<Move> result;
    moves(board,board.turn,[&](Move m){result.push_back(m);});
    return result;
}

static bool can_take_king(const State& s) {
    const U target = s.pieces[5] & s.colors[!s.turn];
    return !target || attacked(s,__builtin_ctzll(target),s.turn);
}

static bool mobile(const State& s) {
    U king = s.pieces[5] & s.colors[s.turn];
    if (king && (kings[__builtin_ctzll(king)] & ~s.colors[s.turn])) return true;
    bool any = false;
    moves(s,s.turn,[&](Move){any=true;});
    return any;
}

// Future keys are only the already visited positions strictly after the game prefix.
static Result adjudicate(const State& s, bool us, const Counts& history,
                         std::initializer_list<State> future_keys) {
    if (can_take_king(s)) return s.turn==us ? Result::win : Result::other;
    if (s.halfmove>=100) return Result::other;
    if (s.halfmove>=4) {
        const auto key=obscuro::repetition_key(s);
        const auto prior=history.find(key);
        int count=1+(prior==history.end()?0:prior->second);
        for (const auto& item:future_keys) count+=item==key;
        if (count>=3) return Result::other;
    }
    if (!mobile(s)) return s.turn==us ? Result::other : Result::win;
    return Result::playing;
}

static std::string key_for(const State& s, const std::vector<Move>& actions) {
    std::string key=observation(s,s.turn);
    std::vector<std::string> names;
    for(auto m:actions) names.push_back(uci(m));
    std::sort(names.begin(),names.end());
    for(auto& a:names) key+=":"+a;
    return key;
}

// Once it is our turn, immediate capture takes precedence over all draw claims.
static bool all_replies_lose(const State& s) {
    bool result=true;
    moves(s,s.turn,[&](Move m){ if(result && !can_take_king(::apply(s,m))) result=false; });
    return result;
}

struct Proof { bool informed=false, shared=false, direct=false; };

static Proof test(const State& b, const Counts& history, Move setup) {
    const bool us=b.turn;
    const State after=::apply(b,setup);
    const Result first=adjudicate(after,us,history,{});
    if(first!=Result::playing) {
        bool won=first==Result::win; return {won,won,won};
    }
    const State key1=obscuro::repetition_key(after);
    std::map<std::string, Actions> shared;
    bool direct=true;
    for(auto reply:menu(after)) {
        const State next=::apply(after,reply);
        const Result second=adjudicate(next,us,history,{key1});
        if(second==Result::win)continue;
        if(second==Result::other)return {};
        direct=false;
        const auto moves_us=menu(next);
        const State key2=obscuro::repetition_key(next);
        Actions wins;
        for(auto follow:moves_us) {
            const State child=::apply(next,follow);
            if(can_take_king(child)) continue;
            // A qualifying ongoing follow-up must attack the enemy king. A
            // no-move win also qualifies even when the enemy king is unattacked.
            U king=child.colors[!us]&child.pieces[5];
            if(king && !attacked(child,__builtin_ctzll(king),us) && mobile(child)) continue;
            Result end=adjudicate(child,us,history,{key1,key2});
            if(end==Result::win || (end==Result::playing && all_replies_lose(child))) wins.insert(uci(follow));
        }
        if(wins.empty())return {};
        auto entry=shared.emplace(key_for(next,moves_us),wins);
        if(!entry.second) {
            auto& left=entry.first->second;
            for(auto it=left.begin();it!=left.end();) {
                if(!wins.count(*it))it=left.erase(it); else ++it;
            }
        }
    }
    return {true,std::all_of(shared.begin(),shared.end(),[](const auto& p){return !p.second.empty();}),direct};
}

static void analyze(const State& s, const Counts& counts, const std::string& id, int ply, const std::string& chosen) {
    std::string shared="-",informed="-",direct="-";
    auto add=[](std::string& dst,const std::string& u){if(dst=="-")dst=u;else dst+=","+u;};
    for(auto m:menu(s)){
        const auto proof=test(s,counts,m);auto u=uci(m);
        if(proof.informed)add(informed,u);
        if(proof.shared)add(shared,u);
        if(proof.direct)add(direct,u);
    }
    std::cout<<id<<' '<<ply<<' '<<chosen<<' '<<informed<<' '<<shared<<' '<<direct<<'\n';
}

int main() {
    initialize();
    std::string id,fen,us,white,black,move;
    while(std::cin>>id>>us) {
        if(id=="fixture"){
            std::getline(std::cin,fen);
            auto b=from_fen(fen);
            Counts h;h[obscuro::repetition_key(b)]++;
            analyze(b,h,us,0,"-");continue;
        }
        State b=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        const bool side=us=="white";
        if(!side && us!="black")throw std::runtime_error("unknown seat");
        Counts counts;int ply=0;
        while(std::cin>>white && white!="END") {
            if(!(std::cin>>black>>move) || white!=observation(b,true) || black!=observation(b,false))
                throw std::runtime_error("private replay mismatch "+id);
            auto legal=menu(b);
            if(std::none_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==move;}))throw std::runtime_error("illegal action "+id);
            counts[obscuro::repetition_key(b)]++;
            const int weights[]={1,3,3,5,9};
            int margin=0;
            for(int i=0;i<5;i++)margin+=weights[i]*(__builtin_popcountll(b.pieces[i]&b.colors[side])-__builtin_popcountll(b.pieces[i]&b.colors[!side]));
            if(b.turn==side && ((b.pieces[3]|b.pieces[4])&b.colors[side]) && margin>=3) analyze(b,counts,id,ply,move);
            b=::apply(b,parse_move(move));ply++;
        }
        if(white!="END")throw std::runtime_error("truncated input "+id);
    }
}
