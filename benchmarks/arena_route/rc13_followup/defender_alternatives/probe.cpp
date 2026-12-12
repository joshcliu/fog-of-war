#include "belief.cpp"
#include "../move_memory/private_features.hpp"
#include <iostream>

namespace {
using Menu = std::vector<Move>;
using Counts = std::unordered_map<State, int, Hash>;

Menu menu(const State& s) {
    Menu out;
    moves(s, s.turn, [&](Move m) { out.push_back(m); });
    return out;
}
int index(const Menu& list, Move move) {
    auto i = std::find_if(list.begin(), list.end(), [&](Move m) {return move_memory::same(m,move);});
    return i == list.end() ? -1 : int(i-list.begin());
}
std::vector<int> identifiers(const Menu& m) {
    std::vector<int> out;
    for (Move a:m) out.push_back((a.from*64+a.to)*8+a.promotion+1);
    std::sort(out.begin(),out.end());
    return out;
}
State key(State s) {
    bool usable=false;
    if (s.ep>=0) moves(s,s.turn,[&](Move m) {
        usable |= m.to==s.ep && s.kind(m.from)==0 && m.from%8!=m.to%8 && !(s.occupied()&bit(m.to));
    });
    if (!usable) s.ep=-1;
    s.halfmove=0;s.fullmove=1;s.promoted=0;
    return s;
}
bool live(const State& s,const Counts& prefix,std::initializer_list<State> tail) {
    if (!survived(s,!s.turn) || s.halfmove>=100) return false;
    State k=key(s);
    auto it=prefix.find(k);
    int count=1+(it==prefix.end()?0:it->second);
    for (const State& t:tail) count+=key(t)==k;
    if (count>=3) return false;
    bool any=false;
    moves(s,s.turn,[&](Move){any=true;});
    return any;
}
auto policy_for(const State& s,const Menu& m,const policy::Table& table) {
    return move_memory::describe(observation(s,s.turn),s.turn,s.fullmove,m,{},table);
}
struct Shadow {
    Move altered;
    State first,second;
    Menu next;
};
void audit(const std::string& id,bool us,const std::vector<State>& boards,
           const Menu& played,const policy::Table& table) {
    Counts prefix;
    for(size_t j=2;j<played.size();++j) {
        const State &origin=boards[j-2],&first=boards[j-1],&now=boards[j];
        ++prefix[key(origin)];
        if(now.turn!=us || now.fullmove<11 || now.fullmove>60)continue;
        Menu prior=menu(origin), current=menu(now);
        auto priorP=policy_for(origin,prior,table), currentP=policy_for(now,current,table);
        double oldCut=.5*priorP.at(index(prior,played[j-2])).probability;
        double newCut=.5*currentP.at(index(current,played[j])).probability;
        auto lastView=observation(first,!us), nowView=observation(now,!us);
        auto lastMenu=identifiers(menu(first));
        std::vector<Shadow> shadows;
        for(size_t i=0;i<prior.size();++i) {
            Move changed=prior[i];
            if(move_memory::same(changed,played[j-2])||priorP[i].probability<oldCut)continue;
            State s1=apply(origin,changed);
            if(observation(s1,!us)!=lastView || !live(s1,prefix,{}))continue;
            Menu defender=menu(s1);
            if(identifiers(defender)!=lastMenu || index(defender,played[j-1])<0)continue;
            State s2=apply(s1,played[j-1]);
            if(observation(s2,!us)!=nowView || !live(s2,prefix,{s1}))continue;
            shadows.push_back({changed,s1,s2,menu(s2)});
        }
        unsigned eligible=0,attacks=0,masked=0,hits=0;
        for(size_t a=0;a<current.size();++a) {
            if(currentP[a].probability<newCut)continue;
            ++eligible;
            Move proposal=current[a];
            State actual=apply(now,proposal);
            if(survived(actual,!us) || !live(actual,prefix,{first,now}))continue;
            ++attacks;
            auto view=observation(actual,!us);
            Menu answers=menu(actual);
            auto ids=identifiers(answers);
            auto forecast=policy_for(actual,answers,table);
            bool ambiguous=false,hit=false;
            for(const auto& shadow:shadows) {
                if(index(shadow.next,proposal)<0)continue;
                State parallel=apply(shadow.second,proposal);
                if(!survived(parallel,!us) || observation(parallel,!us)!=view ||
                   !live(parallel,prefix,{shadow.first,shadow.second}) || identifiers(menu(parallel))!=ids)continue;
                ambiguous=true;
                for(size_t b=0;b<answers.size();++b) {
                    if(forecast[b].probability<.1)continue;
                    if(survived(apply(actual,answers[b]),!us))continue;
                    State safe=apply(parallel,answers[b]);
                    if(!live(safe,prefix,{shadow.first,shadow.second,parallel}))continue;
                    std::cout<<"W "<<id<<' '<<j<<' '<<uci(shadow.altered)<<' '<<uci(proposal)
                             <<' '<<uci(answers[b])<<' '<<forecast[b].probability<<' '
                             <<move_memory::same(proposal,played[j])<<'\n';
                    hit=true;break;
                }
                if(hit)break;
            }
            masked+=ambiguous;hits+=hit;
        }
        std::cout<<"T "<<id<<' '<<j<<' '<<shadows.size()<<' '<<eligible<<' '<<attacks<<' '<<masked<<' '<<hits<<'\n';
    }
}
}

int main(int argc,char** argv) {
    if(argc!=2)return 2;
    initialize();policy::Table table;
    if(!table.load(argv[1]))return 3;
    std::string id,white;bool us;
    while(std::cin>>id>>us) {
        std::vector<State> boards{from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")};
        Menu played;
        while(std::cin>>white && white!="END") {
            std::string black,m;
            if(!(std::cin>>black>>m))throw std::runtime_error("Truncated game");
            const State& s=boards.back();
            if(observation(s,true)!=white || observation(s,false)!=black)throw std::runtime_error("Private frame "+id);
            if(m=="FINAL")continue;
            Move mv=parse_move(m);
            if(index(menu(s),mv)<0)throw std::runtime_error("Illegal transcript "+id);
            played.push_back(mv);boards.push_back(apply(s,mv));
        }
        if(white!="END" || played.empty())throw std::runtime_error("Missing ending "+id);
        audit(id,us,boards,played,table);
    }
}
