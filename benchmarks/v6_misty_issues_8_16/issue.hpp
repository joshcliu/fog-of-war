struct PolicyCheckpoints {
    Vec previous;
    int previous_leader=-1, previous_round=0, checkpoints=0;
    double largest_change=0.;
    bool intact=true;

    bool ready(const Vec& policy,int round,double fraction) {
        if(!intact || checkpoints==3 || fraction<.5)return false;
        const double start=.5+.125*checkpoints;
        if(fraction<start)return false;
        if(fraction>=(checkpoints==2?.90:start+.125)){intact=false;return false;}
        int leader=int(std::max_element(policy.begin(),policy.end())-policy.begin());
        if(policy[leader]<.80)intact=false;
        if(checkpoints){
            double movement=0.;
            for(size_t a=0;a<policy.size();++a)movement+=std::abs(policy[a]-previous[a]);
            largest_change=std::max(largest_change,movement);
            if(leader!=previous_leader || movement>.04 || round-previous_round<4)intact=false;
        }
        previous=policy;previous_round=round;previous_leader=leader;++checkpoints;
        return checkpoints==3 && intact;
    }
};

inline U own_nonpawns(const State& board,bool side){
    return board.colors[side] & ~(board.pieces[0]|board.pieces[5]);
}
inline bool can_recapture(U missing, const State& state,const std::vector<Move>& menu){
    if(!missing || (missing&(missing-1)) || !(missing&state.colors[!state.turn]))return false;
    return std::any_of(menu.begin(),menu.end(),[&](Move m){return bool(missing&bit(m.to));});
}
