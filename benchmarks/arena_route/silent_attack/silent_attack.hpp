// Unseen king attacks. Opt-in root rule for the v7 worker; off unless FOW_SILENT_ATTACK is set.
//
// After our move, the defender sees a square only if one of its pieces stands there or can
// move there. An attack on its king is "unseen" on a board when none of our attacking pieces
// stands on such a square, so the defender receives no sign of it. In saved top-30 arena
// games the defender's next move lost the king in roughly a quarter of these positions.
//
// For every legal move we count the share of compatible boards on which the move is an
// unseen king attack and the share on which it leaves our own king capturable. The searched
// move is replaced only by a move that attacks on at least `threshold` of the boards and is
// no more than `extra_loss` riskier for our own king than the searched move.
#pragma once

namespace obscuro {
struct SilentAttack {
    bool overridden=false;
    Move move{};
    double best_share=0.,searched_share=0.,best_loss=0.,searched_loss=0.;
    size_t boards=0,actions=0;
};

inline U king_attackers(const State& s,int square,bool side) {
    U own=s.colors[side],occupied=s.occupied();
    return ((pawns[!side][square]&s.pieces[0]) | (knights[square]&s.pieces[1]) | (kings[square]&s.pieces[5]) |
            (slides(square,occupied,true,false)&(s.pieces[2]|s.pieces[4])) |
            (slides(square,occupied,false,true)&(s.pieces[3]|s.pieces[4]))) & own;
}

inline SilentAttack silent_attack(const std::vector<State>& states,bool side,Move searched,double threshold,
                                  double extra_loss,double deadline,size_t board_limit=20000) {
    SilentAttack out;
    if(states.empty())return out;
    // We always see every destination of our own legal moves, so the move list is the same
    // on every compatible board.
    std::vector<Move> actions;
    ::moves(states[0],side,[&](Move m){actions.push_back(m);});
    out.actions=actions.size();
    if(actions.empty())return out;
    std::vector<double> silent(actions.size()),loss(actions.size());
    size_t stride=std::max<size_t>(1,states.size()/board_limit);
    for(size_t i=0;i<states.size();i+=stride){
        if((out.boards&31)==0&&out.boards&&now()>=deadline)break;
        const State& board=states[i];
        for(size_t a=0;a<actions.size();a++){
            State child;
            try{child=::apply(board,actions[a]);}catch(const std::runtime_error&){continue;}
            U mine=child.pieces[5]&child.colors[side],theirs=child.pieces[5]&child.colors[!side];
            if(!mine||attacked(child,__builtin_ctzll(mine),!side)){loss[a]+=1;continue;}
            if(!theirs)continue;
            int king=__builtin_ctzll(theirs);
            U attackers=king_attackers(child,king,side);
            if(attackers&&!(attackers&::visible(child,!side)))silent[a]+=1;
        }
        out.boards++;
    }
    if(!out.boards)return out;
    size_t chosen=actions.size();
    for(size_t a=0;a<actions.size();a++){
        silent[a]/=out.boards;loss[a]/=out.boards;
        if(actions[a].from==searched.from&&actions[a].to==searched.to&&actions[a].promotion==searched.promotion)chosen=a;
    }
    if(chosen==actions.size())return out;
    out.searched_share=silent[chosen];out.searched_loss=loss[chosen];
    size_t best=chosen;
    for(size_t a=0;a<actions.size();a++){
        if(loss[a]>loss[chosen]+extra_loss)continue;
        if(silent[a]>silent[best]+1e-12||(std::abs(silent[a]-silent[best])<=1e-12&&loss[a]<loss[best]-1e-12))best=a;
    }
    out.best_share=silent[best];out.best_loss=loss[best];
    if(best!=chosen&&silent[best]>=threshold){out.overridden=true;out.move=actions[best];}
    return out;
}

// Second rule: weigh the chance of a real unseen attack against the chance of losing the moved piece.
//
// Against plain v7 in 362 unseen attacks on Sketch5, the defender lost at once to 32% of queen
// attacks, 38% of rook attacks, 8% of bishop and 12% of knight attacks; 12% before ply 20, about
// 28% at plies 40-59 and 34-38% later. The first rule fired only above a fixed share of boards and
// ignored whether the moved piece could be taken, so at a low share it gave queens and rooks away.
// Here each move gets
//     value = (conversion-weighted share of boards with an unseen attack) * 0.5
//           - (share of boards where the moved piece can be captured) * piece value * 0.04
//           - 0.01
// in rough win-probability units, and replaces the searched move only if its value is at least
// `threshold` and its own-king risk is no higher than the searched move's.
struct AttackValue {
    bool overridden=false;
    Move move{};
    double best_value=0.,best_share=0.,best_hang=0.,searched_share=0.,searched_loss=0.;
    double least_loss=0.;          // lowest own-king risk over all legal moves
    size_t safe_actions=0;         // moves that keep our king safe on every compatible board examined
    size_t boards=0,actions=0;
};

inline AttackValue attack_value(const std::vector<State>& states,bool side,Move searched,double threshold,
                                size_t own_move,double deadline,size_t board_limit=20000) {
    static const double conversion[6]={0.,.12,.08,.38,.32,0.};      // pawn knight bishop rook queen king
    static const double worth[6]={1.,3.,3.,5.,9.,0.};
    AttackValue out;
    if(states.empty())return out;
    std::vector<Move> actions;
    ::moves(states[0],side,[&](Move m){actions.push_back(m);});
    out.actions=actions.size();
    if(actions.empty())return out;
    double phase=own_move<=10?.4:own_move<=20?.5:own_move<=30?.9:1.15;
    std::vector<double> gain(actions.size()),share(actions.size()),hang(actions.size()),loss(actions.size());
    size_t stride=std::max<size_t>(1,states.size()/board_limit);
    for(size_t i=0;i<states.size();i+=stride){
        if((out.boards&31)==0&&out.boards&&now()>=deadline)break;
        const State& board=states[i];
        for(size_t a=0;a<actions.size();a++){
            State child;
            try{child=::apply(board,actions[a]);}catch(const std::runtime_error&){continue;}
            U mine=child.pieces[5]&child.colors[side],theirs=child.pieces[5]&child.colors[!side];
            if(!mine||attacked(child,__builtin_ctzll(mine),!side)){loss[a]+=1;continue;}
            if(attacked(child,actions[a].to,!side))hang[a]+=1;
            if(!theirs)continue;
            U attackers=king_attackers(child,__builtin_ctzll(theirs),side);
            if(!attackers||(attackers&::visible(child,!side)))continue;
            double best=0.;
            while(attackers){int kind=child.kind(pop(attackers));if(kind>=0)best=std::max(best,conversion[kind]);}
            gain[a]+=best;share[a]+=1;
        }
        out.boards++;
    }
    if(!out.boards)return out;
    size_t chosen=actions.size();
    for(size_t a=0;a<actions.size();a++){
        gain[a]/=out.boards;share[a]/=out.boards;hang[a]/=out.boards;loss[a]/=out.boards;
        if(actions[a].from==searched.from&&actions[a].to==searched.to&&actions[a].promotion==searched.promotion)chosen=a;
    }
    if(chosen==actions.size())return out;
    out.searched_share=share[chosen];out.searched_loss=loss[chosen];
    out.least_loss=*std::min_element(loss.begin(),loss.end());
    out.safe_actions=std::count_if(loss.begin(),loss.end(),[](double x){return x<=0.;});
    size_t best=actions.size();double best_value=-1.;
    for(size_t a=0;a<actions.size();a++){
        if(loss[a]>loss[chosen]+1e-12||share[a]<=0.)continue;
        int kind=states[0].kind(actions[a].from);
        double value=gain[a]*phase*.5-hang[a]*worth[kind<0?0:kind]*.04-.01;
        if(value>best_value){best_value=value;best=a;}
    }
    if(best==actions.size())return out;
    out.best_value=best_value;out.best_share=share[best];out.best_hang=hang[best];
    if(best!=chosen&&best_value>=threshold){out.overridden=true;out.move=actions[best];}
    return out;
}
}
