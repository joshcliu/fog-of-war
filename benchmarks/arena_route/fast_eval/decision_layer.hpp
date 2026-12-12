// Root decision layer for the v7 worker. Off unless FOW_LAYER=1.
//
// The search values each root move from at most a few dozen sampled boards. Two events are rare
// on any one board but decide many games, so here they are measured over every compatible board:
//   - the share of boards on which the move leaves our own king capturable, and
//   - the share on which it attacks the enemy king with no attacker on a square the defender sees.
// Each legal move is scored in the search's own units (-1 loss .. +1 win):
//     score = search value
//           - 2 * min(1, king_scale * own-king share)
//           + attack_scale * phase * conversion * P(real | unseen-attack share)
//           - hang_scale * 0.08 * piece value * capture share      (only for moves that attack)
//           - expose_scale * exposure(unwatched squares on open lines to our king after the move)
//           + see_scale * (squares we see after the move, relative to the searched move)
//           - hide_scale * (our pieces the opponent sees after the move, relative to the searched move)
// and the best-scored move replaces the searched one when it is ahead by at least `gap`.
// Conversion weights and phase factors come from unseen attacks on plain v7 played on Sketch5
// (queen 32%, rook 38%, knight 12%, bishop 8% lost at once; 12% before ply 20, 34-38% after ply 60).
// A plain count of boards overstates how often the attack is real: in games, moves chosen at a
// mean share of 0.42 were real 15% of the time, 0.69 -> 52%, 0.94 -> 74%. P(real | share) is
// therefore taken as (share - 0.25) / 0.75, zero below a quarter of the boards, and the attack
// term is dropped once our own board set has overflowed and is only a sample.
// Exposure: in 808k decisions from saved top-30 arena games, the mover was under an unseen king
// attack on 0% of turns with no unwatched square on an open line (or knight jump) to its king,
// 0.65% with 1-2 such squares, 2.6% with 3-5, 4.3% with 6-9 and 5.0% with ten or more. Plain v7
// loses about 30% of those attacks, and the exposure lasts several turns, so the table below
// charges roughly three turns of that risk in search units.
// Vision: in 1,139 games between v7 variants on Sketch5 with material level at ply 24, the side
// that saw at least three more squares than its opponent over plies 10-24 scored 64-66% and the
// side that saw at least three fewer scored about 39%. The see term credits each extra square we
// would see after a move; its size is a guess to be settled by games.
// Hiding: plain v7 lost at once to 15% of unseen king attacks while tracking under 100 boards, 35%
// at 100-10k and 52% at 10k-1M; seats whose board set overflowed scored 35-42% and seats that lost
// track scored 25%. At the same move number v7 tracked about five to eight times more boards when
// it saw none of our pieces than when it saw two or more. The hide term charges each of our pieces
// the opponent would see after a move; its size is a guess to be settled by games.
// Own-king shares need no such correction: over 3,656 turns the searched move lost the king at
// once on 0% of turns at share 0, 12% at 5-15%, 21% at 15-40% and 67% above 40%.
#pragma once

namespace obscuro {
struct LayerOptions {
    bool enabled=false,sampled_belief=false;
    double king_scale=1.,attack_scale=1.,hang_scale=1.,gap=.02,expose_scale=0.,see_scale=0.,hide_scale=0.;
    size_t see_turns=0;            // apply the see term on own moves up to this number (0 = never)
    size_t hide_turns=0;           // same for the hide term
};
struct LayerResult {
    bool overridden=false;
    Move move{};
    double searched_score=0.,best_score=0.,searched_value=0.,best_value=0.;
    double searched_loss=0.,best_loss=0.,least_loss=0.,best_attack=0.,best_hang=0.,searched_attack=0.;
    double searched_exposure=0.,best_exposure=0.,searched_seen=0.,best_seen=0.,searched_shown=0.,best_shown=0.;
    double value_spread=0.;        // highest minus lowest search value over the legal moves
    size_t searched_rank=0,distinct_values=0;   // searched move's rank by search value (0 = highest)
    size_t safe_actions=0,boards=0,actions=0;
};

inline U layer_king_attackers(const State& s,int square,bool side) {
    U own=s.colors[side],occupied=s.occupied();
    return ((pawns[!side][square]&s.pieces[0]) | (knights[square]&s.pieces[1]) | (kings[square]&s.pieces[5]) |
            (slides(square,occupied,true,false)&(s.pieces[2]|s.pieces[4])) |
            (slides(square,occupied,false,true)&(s.pieces[3]|s.pieces[4]))) & own;
}

// Squares from which an unseen queen, rook, bishop or knight could attack our king: squares we
// cannot see on rays from the king that are not cut off by our own pieces or a visible enemy piece.
inline int unwatched_king_squares(const State& s,bool side) {
    U king=s.pieces[5]&s.colors[side];
    if(!king)return 0;
    int square=__builtin_ctzll(king),file=square%8,rank=square/8,count=0;
    U seen=::visible(s,side),own=s.colors[side],enemy=s.colors[!side];
    static const int steps[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
    for(auto& step:steps){
        for(int f=file+step[0],r=rank+step[1];f>=0&&f<8&&r>=0&&r<8;f+=step[0],r+=step[1]){
            U b=bit(r*8+f);
            if(own&b)break;
            if(!(seen&b)){count++;continue;}
            if(enemy&b)break;
        }
    }
    U jumps=knights[square]&~seen&~own;
    return count+__builtin_popcountll(jumps);
}
inline double exposure_cost(double squares) {
    static const double knots[5][2]={{0.,0.},{1.5,.012},{4.,.047},{7.5,.077},{10.,.09}};
    if(squares<=0.)return 0.;
    for(int i=1;i<5;i++)if(squares<=knots[i][0]){
        double w=(squares-knots[i-1][0])/(knots[i][0]-knots[i-1][0]);
        return knots[i-1][1]+w*(knots[i][1]-knots[i-1][1]);
    }
    return .09;
}

inline LayerResult decision_layer(const std::vector<State>& states,bool side,const std::vector<Move>& actions,
                                  const Vec& values,size_t searched,size_t own_move,const LayerOptions& opt,
                                  double deadline,size_t board_limit=20000) {
    static const double conversion[6]={0.,.12,.08,.38,.32,0.};      // pawn knight bishop rook queen king
    static const double worth[6]={1.,3.,3.,5.,9.,0.};
    LayerResult out;
    out.actions=actions.size();
    if(states.empty()||actions.empty()||values.size()!=actions.size()||searched>=actions.size())return out;
    double phase=own_move<=10?.4:own_move<=20?.5:own_move<=30?.9:1.15;
    std::vector<double> gain(actions.size()),share(actions.size()),hang(actions.size()),loss(actions.size());
    std::vector<double> exposed(actions.size()),seen(actions.size()),shown(actions.size());
    const bool see=opt.see_scale>0.&&own_move<=opt.see_turns;
    const bool hide=opt.hide_scale>0.&&own_move<=opt.hide_turns;
    size_t stride=std::max<size_t>(1,states.size()/board_limit);
    size_t exposure_stride=std::max<size_t>(1,(states.size()/stride)/400),exposure_boards=0;
    for(size_t i=0;i<states.size();i+=stride){
        if((out.boards&31)==0&&out.boards&&now()>=deadline)break;
        const State& board=states[i];
        for(size_t a=0;a<actions.size();a++){
            State child;
            try{child=::apply(board,actions[a]);}catch(const std::runtime_error&){continue;}
            U mine=child.pieces[5]&child.colors[side],theirs=child.pieces[5]&child.colors[!side];
            if(!mine||attacked(child,__builtin_ctzll(mine),!side)){loss[a]+=1;continue;}
            if(opt.expose_scale>0.&&out.boards%exposure_stride==0)exposed[a]+=unwatched_king_squares(child,side);
            if(see&&out.boards%exposure_stride==0)seen[a]+=__builtin_popcountll(::visible(child,side));
            if(hide&&out.boards%exposure_stride==0)shown[a]+=__builtin_popcountll(::visible(child,!side)&child.colors[side]);
            if(attacked(child,actions[a].to,!side))hang[a]+=1;
            if(!theirs)continue;
            U attackers=layer_king_attackers(child,__builtin_ctzll(theirs),side);
            if(!attackers||(attackers&::visible(child,!side)))continue;
            double best=0.;
            while(attackers){int kind=child.kind(pop(attackers));if(kind>=0)best=std::max(best,conversion[kind]);}
            gain[a]+=best;share[a]+=1;
        }
        if(out.boards%exposure_stride==0)exposure_boards++;
        out.boards++;
    }
    if(!out.boards)return out;
    std::vector<double> score(actions.size());
    for(size_t a=0;a<actions.size();a++){
        gain[a]/=out.boards;share[a]/=out.boards;hang[a]/=out.boards;loss[a]/=out.boards;
        int kind=states[0].kind(actions[a].from);
        score[a]=values[a]-2.*std::min(1.,opt.king_scale*loss[a]);
        double real=opt.sampled_belief?0.:std::max(0.,(share[a]-.25)/.75);
        if(real>0.&&opt.attack_scale>0.){
            gain[a]=gain[a]/share[a]*real;      // conversion of the attacking piece times P(real)
            score[a]+=opt.attack_scale*phase*gain[a]-opt.hang_scale*.08*worth[kind<0?0:kind]*hang[a];
        }else gain[a]=0.;
        if(opt.expose_scale>0.&&exposure_boards){
            exposed[a]/=exposure_boards;score[a]-=opt.expose_scale*exposure_cost(exposed[a]);
        }
        if(see&&exposure_boards)seen[a]/=exposure_boards;
        if(hide&&exposure_boards)shown[a]/=exposure_boards;
    }
    if(see)for(size_t a=0;a<actions.size();a++)score[a]+=opt.see_scale*(seen[a]-seen[searched]);
    if(hide)for(size_t a=0;a<actions.size();a++)score[a]-=opt.hide_scale*(shown[a]-shown[searched]);
    size_t best=size_t(std::max_element(score.begin(),score.end())-score.begin());
    out.value_spread=*std::max_element(values.begin(),values.end())-*std::min_element(values.begin(),values.end());
    for(double v:values)out.searched_rank+=v>values[searched]+1e-12;
    {Vec sorted=values;std::sort(sorted.begin(),sorted.end());
     out.distinct_values=size_t(std::unique(sorted.begin(),sorted.end(),[](double a,double b){return std::abs(a-b)<1e-9;})-sorted.begin());}
    out.searched_score=score[searched];out.best_score=score[best];
    out.searched_value=values[searched];out.best_value=values[best];
    out.searched_loss=loss[searched];out.best_loss=loss[best];out.least_loss=*std::min_element(loss.begin(),loss.end());
    out.searched_attack=gain[searched];out.best_attack=gain[best];out.best_hang=hang[best];
    out.searched_exposure=exposed[searched];out.best_exposure=exposed[best];
    out.searched_seen=seen[searched];out.best_seen=seen[best];
    out.searched_shown=shown[searched];out.best_shown=shown[best];
    out.safe_actions=std::count_if(loss.begin(),loss.end(),[](double x){return x<=0.;});
    if(best!=searched&&score[best]>=score[searched]+opt.gap){out.overridden=true;out.move=actions[best];}
    return out;
}
}
