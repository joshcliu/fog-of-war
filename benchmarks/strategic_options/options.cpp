// Search a contingent second move shared by identical pairs of private observations.
#include "../contextual_search/history.cpp"
#include <map>

namespace options {
struct TimedOut {};
struct Budget {
    Clock::time_point end;
    explicit Budget(double seconds) : end(Clock::now()+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(seconds))) {}
    void check() const { if (Clock::now()>=end) throw TimedOut{}; }
};

int key(Move m) { return m.from | (m.to<<6) | ((m.promotion+1)<<12); }
Move unpack(int k) { return {k&63,(k>>6)&63,(k>>12)-1}; }
bool can_take_king(const State& b) {
    U king=b.pieces[5]&b.colors[!b.turn];
    return !king || attacked(b,__builtin_ctzll(king),b.turn);
}
std::vector<Move> menu(const State& b) {
    std::vector<Move> out;
    moves(b,b.turn,[&](Move m){out.push_back(m);});
    return out;
}
// Opponent can establish this attack before choosing m using its current
// visible squares and the known effects of its own move. Unknown ray squares block proof.
bool known_exposed(const State& after,bool side,U known) {
    U king=after.colors[side]&after.pieces[5];
    if(!king) return true;
    int k=__builtin_ctzll(king);
    U enemy=after.colors[!side]&known;
    if ((knights[k]&after.pieces[1]&enemy) || (pawns[side][k]&after.pieces[0]&enemy) ||
        (kings[k]&after.pieces[5]&enemy)) return true;
    U occluded=after.occupied() | ~known;
    return (slides(k,occluded,true,false)&(after.pieces[2]|after.pieces[4])&enemy) ||
           (slides(k,occluded,false,true)&(after.pieces[3]|after.pieces[4])&enemy);
}
struct Reply {State board; double mass;};
std::vector<Reply> responses(const State& b,const std::vector<Move>& choices,const double* logits,const double* head) {
    std::vector<Reply> out;
    const U mask=visible(b,b.turn);
    const auto probs=policy(observation(b,b.turn),b.turn,choices,logits,head);
    double remaining=0.;
    for(size_t i=0;i<choices.size();++i) {
        const Move m=choices[i];
        State child=::apply(b,m);
        // Castling, en passant and the destination are already visible to the mover.
        const double w=known_exposed(child,b.turn,mask|bit(m.from)|bit(m.to)) ? 0. : probs[i];
        out.push_back({child,w});
        remaining+=w;
    }
    for(size_t i=0;i<out.size();++i) out[i].mass=remaining>0. ? out[i].mass/remaining : probs[i];
    return out;
}
const double piece_value[]={1.,3.,3.,5.,9.};
double board_value(const State& b,bool hero) {
    double v=0.;
    for(int p=0;p<5;++p)
        v+=piece_value[p]*(__builtin_popcountll(b.colors[hero]&b.pieces[p])-__builtin_popcountll(b.colors[!hero]&b.pieces[p]));
    return .65*std::tanh(v/8.);
}
double leaf(const State& b,bool hero,const double* logits,const double* head) {
    // It is the defender's turn. A king capture takes precedence over draws.
    if(can_take_king(b))return -1.;
    if(b.halfmove>=100)return 0.;
    const auto choices=menu(b);
    if(choices.empty())return 1.;
    const double positional=board_value(b,hero);
    if(survived(b,b.turn))return positional;
    double win=0.;
    for(const auto& r:responses(b,choices,logits,head)) if(can_take_king(r.board))win+=r.mass;
    return win+(1.-win)*positional;
}
struct Group {
    double mass=0.;
    unsigned states=0;
    std::map<int,double> values;
    void add(const State& b,double w,const std::vector<Move>& choices,const double* logits,const double* head,const Budget& budget) {
        std::map<int,double> common;
        size_t count=0;
        for(const Move m:choices) {
            if((count++&15)==0)budget.check();
            const int k=key(m);
            const auto prev=values.find(k);
            if(states && prev==values.end())continue;
            common[k]=(states?prev->second:0.)+w*leaf(::apply(b,m),b.turn,logits,head);
        }
        values.swap(common);
        mass+=w;
        ++states;
    }
};
struct Recommendation {char first[65],second[65],move[6]; double mass;};
}

// status -1 for invalid private data, 0 for the deadline, 1 for complete.
extern "C" int options_profile(const char* const* fens,int n,const char* view,const char* const* candidates,int count,
                               double seconds,double* features,int* survivors) {
    using namespace options;
    try {
        initialize();
        Budget budget(seconds);
        std::fill(features,features+3*count,0.); *survivors=0;
        for(int i=0;i<n;++i) {
            const State b=from_fen(fens[i]);
            if(observation(b,b.turn)!=view)return -1;
            if(can_take_king(b)||b.halfmove>=100)continue;
            const auto legal=menu(b); if(legal.empty())continue;
            std::unordered_set<int> keys;for(auto m:legal)keys.insert(key(m));
            ++*survivors;
            for(int j=0;j<count;++j) {
                budget.check();
                const Move m=parse_move(candidates[j]);
                if(!keys.count(key(m)))return -1;
                const auto after=::apply(b,m);
                double* v=features+3*j;
                if(can_take_king(after)){v[0]+=1.;continue;}
                if(after.halfmove>=100)continue;
                const auto replies=menu(after);
                if(replies.empty())continue;
                v[1]+=!survived(after,after.turn);
                int danger=0;
                for(auto r:replies) {
                    const auto child=::apply(after,r);
                    danger+=!can_take_king(child) && child.halfmove<100 && !survived(child,b.turn);
                }
                v[2]+=double(danger)/replies.size();
            }
        }
        if(*survivors)for(int k=0;k<3*count;++k)features[k]/=*survivors;
        return 1;
    } catch(const TimedOut&) {return 0;} catch(const std::exception&) {return -1;}
}
extern "C" int options_evaluate(const char* const* fens,int n,const char* view,const char* action,
                                const double* logits,const double* head,double seconds,
                                options::Recommendation* table,int capacity,int* size,double* stats) {
    using namespace options;
    try {
        initialize();
        Budget budget(seconds);
        std::map<std::pair<std::string,std::string>,Group> groups;
        int live=0,edges=0;
        double total=0.,terminal=0.;
        const Move m=parse_move(action);
        for(int i=0;i<n;++i) {
            budget.check();
            const State b=from_fen(fens[i]);
            if(observation(b,b.turn)!=view)return -1;
            if(can_take_king(b)||b.halfmove>=100)continue;
            auto choices=menu(b);if(choices.empty())continue;
            if(std::none_of(choices.begin(),choices.end(),[&](Move z){return key(z)==key(m);} ))return -1;
            ++live;
            const State after=::apply(b,m);
            if(can_take_king(after)){total-=1.;terminal+=1.;continue;}
            if(after.halfmove>=100){terminal+=1.;continue;}
            auto replies=menu(after);
            if(replies.empty()){total+=1.;terminal+=1.;continue;}
            const auto first=observation(after,b.turn);
            for(const auto& r:responses(after,replies,logits,head)) {
                if(r.mass<=0.)continue;
                ++edges;
                const auto& child=r.board;
                if(can_take_king(child)){total+=r.mass;terminal+=r.mass;continue;}
                if(child.halfmove>=100){terminal+=r.mass;continue;}
                const auto followups=menu(child);
                if(followups.empty()){total-=r.mass;terminal+=r.mass;continue;}
                groups[{first,observation(child,b.turn)}].add(child,r.mass,followups,logits,head,budget);
            }
        }
        if(!live||int(groups.size())>capacity)return -1;
        *size=0;
        double mass=terminal;
        for(const auto& [history,g]:groups) {
            if(g.values.empty())return 2; // No shared action: ordinary bot retains the turn.
            auto best=g.values.begin();
            for(auto it=best;it!=g.values.end();++it) {
                if(it->second>best->second || (it->second==best->second && uci(unpack(it->first))<uci(unpack(best->first))))best=it;
            }
            auto& row=table[(*size)++];
            copy_string(history.first,row.first,sizeof(row.first));copy_string(history.second,row.second,sizeof(row.second));
            copy_string(uci(unpack(best->first)),row.move,sizeof(row.move));row.mass=g.mass/live;
            total+=best->second; mass+=g.mass;
        }
        if(std::abs(mass/live-1.)>1.e-8)return -1;
        stats[0]=total/live;stats[1]=terminal/live;stats[2]=edges;stats[3]=live;
        return 1;
    } catch(const TimedOut&){return 0;} catch(const std::exception&){return -1;}
}
extern "C" int options_known(const char* fen,const char* own) {
    using namespace options;
    initialize();
    const State b=from_fen(fen);
    const Move m=parse_move(own);
    return known_exposed(::apply(b,m),b.turn,visible(b,b.turn)|bit(m.from)|bit(m.to));
}
