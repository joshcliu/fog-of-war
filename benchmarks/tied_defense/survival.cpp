// A shared/private follow-up policy for a fixed first move, trained on the sampled roots.
#include "../contextual_search/reply_views.cpp"
#include <map>

namespace {
int move_key(Move m) { return m.from + 64*m.to + 4096*(m.promotion+1); }

struct ActionMass { double seen=0., safe=0.; };
struct ObservationGroup { double weight=0.; std::map<int, ActionMass> actions; };
struct Branch { State board; std::string view; double model, uniform; int ending; };

std::vector<Branch> responses(const State& after, bool hero, const double* logits, const double* head) {
    std::vector<Move> menu;
    moves(after,!hero,[&](Move m){menu.push_back(m);});
    auto probabilities=policy(observation(after,!hero),!hero,menu,logits,head);
    std::string first=observation(after,hero);
    std::vector<Branch> branches;
    for(size_t i=0;i<menu.size();++i) {
        auto child=::apply(after,menu[i]);
        int result=result_for(child,hero);
        branches.push_back({child,result ? "" : first+observation(child,hero),
                            probabilities[i],1./menu.size(),result});
    }
    return branches;
}

double survival(const State& state, bool hero) { return result_for(state,hero)==2 ? 0. : 1.; }
}

// Return immediate survival, best shared follow-up survival, omniscient upper bound,
// number of observation groups, and two replay estimates each for survival and seen mass.
extern "C" int fit_defense(const char* const* fens, const int* counts, int n,
                           int is_white, const char* first_move, const double* logits,
                           const double* head, const char* evaluation_fen, double* out) {
    try {
        initialize();
        const bool hero=is_white!=0;
        const Move first=parse_move(first_move);
        std::map<std::string, ObservationGroup> groups;
        double total=0., first_safe=0., terminal_safe=0., oracle=0.;
        for(int i=0;i<n;++i) {
            const State root=from_fen(fens[i]);
            if(root.turn!=hero || result_for(root,hero) || counts[i]<=0) return -1;
            const double w=counts[i];
            total+=w;
            const auto after=::apply(root,first);
            const int result=result_for(after,hero);
            first_safe+=w*(result!=2);
            if(result) { terminal_safe+=w*(result!=2);continue; }
            for(const auto& reply:responses(after,hero,logits,head)) {
                double mass=w*reply.model;
                if(reply.ending) { terminal_safe+=mass*(reply.ending!=2);continue; }
                auto& group=groups[reply.view];
                group.weight+=mass;
                double highest=0.;
                moves(reply.board,hero,[&](Move m){
                    double value=survival(::apply(reply.board,m),hero);
                    auto& action=group.actions[move_key(m)];
                    action.seen+=mass; action.safe+=mass*value;
                    highest=std::max(highest,value);
                });
                oracle+=mass*highest;
            }
        }
        if(total<=0.) return -2;
        double shared=terminal_safe;
        std::map<std::string,int> choices;
        for(const auto& [view,group]:groups) {
            double best=-1.;
            int chosen=-1;
            for(const auto& [key,action]:group.actions) {
                if(std::abs(action.seen-group.weight)>1e-9*group.weight) continue;
                if(action.safe>best+1e-12*group.weight) { best=action.safe; chosen=key; }
            }
            if(chosen<0) return -3;
            choices[view]=chosen;shared+=best;
        }
        out[0]=first_safe/total;out[1]=shared/total;out[2]=(terminal_safe+oracle)/total;out[3]=groups.size();
        if(shared>first_safe+1e-8 || shared>terminal_safe+oracle+1e-8) return -4;
        if(!evaluation_fen || !*evaluation_fen) return 1;

        const auto after=::apply(from_fen(evaluation_fen),first);
        int ending=result_for(after,hero);
        if(ending) { out[4]=out[5]=(ending!=2);return 1; }
        for(const auto& reply:responses(after,hero,logits,head)) {
            bool known=false;
            double value=1.;
            if(reply.ending) value=(reply.ending!=2);
            else {
                const auto pos=choices.find(reply.view);
                known=pos!=choices.end();
                std::vector<Move> menu;
                moves(reply.board,hero,[&](Move m){menu.push_back(m);});
                Move chosen{};
                if(known) {
                    auto it=std::find_if(menu.begin(),menu.end(),[&](Move m){ return move_key(m)==pos->second; });
                    if(it==menu.end()) return -5;
                    chosen=*it;
                } else {
                    std::sort(menu.begin(),menu.end(),[](Move a,Move b){return move_key(a)<move_key(b);});
                    auto p=policy(observation(reply.board,hero),hero,menu,logits,head);
                    chosen=menu[std::distance(p.begin(),std::max_element(p.begin(),p.end()))];
                }
                value=survival(::apply(reply.board,chosen),hero);
                out[8]+=reply.model;out[9]+=reply.uniform;
            }
            out[4]+=reply.model*value;out[5]+=reply.uniform*value;
            out[6]+=reply.model*known;out[7]+=reply.uniform*known;
        }
        return 1;
    } catch(...) { return -6; }
}

// Return the exact immediate-loss count in the usable logged root draws.
extern "C" int root_losses(const char* const* fens,const int* counts,int n,const char* view,
                           int is_white,const char* const* legal,int m,int* accepted,int* losses) {
    try {
        initialize();
        const bool side=is_white!=0;
        std::map<int,int> columns;
        for(int j=0;j<m;++j) columns[move_key(parse_move(legal[j]))]=j;
        if(int(columns.size())!=m) return -1;
        for(int i=0;i<n;++i) {
            const auto root=from_fen(fens[i]);
            if(root.turn!=side || observation(root,side)!=view || result_for(root,side)) continue;
            std::vector<Move> menu;
            moves(root,side,[&](Move mv){menu.push_back(mv);});
            if(int(menu.size())!=m || std::any_of(menu.begin(),menu.end(),[&](Move mv){return !columns.count(move_key(mv));})) continue;
            accepted[i]=1;
            for(const auto mv:menu) {
                if(result_for(::apply(root,mv),side)==2) losses[columns.at(move_key(mv))]+=counts[i];
            }
        }
        return 1;
    } catch(...) {return -2;}
}
