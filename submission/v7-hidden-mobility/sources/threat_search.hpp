// Experimental expansion priorities, never action values or a final-move veto.
// Inputs are sampled search hypotheses. The caller aggregates these signals
// over a shared information set before using them to guide exploration.
#pragma once
#include "runtime.hpp"

namespace obscuro {
struct KingDanger {
    int square=-1;
    U attacked_zone=0,screened_sliders=0;
    bool checked() const {return square>=0&&(attacked_zone&bit(square));}
    bool any() const {return attacked_zone||screened_sliders;}
};
struct ThreatPosition {
    std::array<KingDanger,2> kings;
};
inline ThreatPosition threat_position(const State& board) {
    ThreatPosition result;
    constexpr int directions[8][2]={{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
    for(bool side:{false,true}){
        auto& danger=result.kings[side];U king=board.pieces[5]&board.colors[side];
        if(!king)continue;
        danger.square=__builtin_ctzll(king);
        // Friendly-occupied neighbors are not escape destinations. Their removal
        // can therefore reveal a newly attacked escape square on the next node.
        U zone=bit(danger.square)|(::kings[danger.square]&~board.colors[side]);
        while(zone){int square=pop(zone);if(attacked(board,square,!side))danger.attacked_zone|=bit(square);}
        // A slider with exactly one intervening piece can become a direct king
        // attack after that piece moves or is captured. Extra blockers suppress
        // this feature; ordinary closed opening files do not all become threats.
        for(int direction=0;direction<8;direction++){
            int f=danger.square%8,r=danger.square/8;bool screened=false;
            while(true){
                f+=directions[direction][0];r+=directions[direction][1];
                if(f<0||f>7||r<0||r>7)break;
                int square=r*8+f;if(!(board.occupied()&bit(square)))continue;
                if(!screened){screened=true;continue;}
                U sliders=board.pieces[4]|board.pieces[direction<4?3:2];
                if(sliders&board.colors[!side]&bit(square))danger.screened_sliders|=bit(square);
                break;
            }
        }
    }
    return result;
}
inline double threat_transition(const ThreatPosition& before,const ThreatPosition& after) {
    double score=0.;
    for(bool side:{false,true}){
        const auto& a=before.kings[side];const auto& b=after.kings[side];
        if(a.square<0||b.square<0)continue;
        bool relocated=a.square!=b.square;
        if(b.checked()&&(!a.checked()||relocated))score+=1.;
        score+=.5*__builtin_popcountll(b.screened_sliders&~a.screened_sliders);
        score+=.125*__builtin_popcountll((b.attacked_zone&~bit(b.square))&~a.attacked_zone);
        if(relocated&&(a.any()||b.any()))score+=.25;
    }
    return std::min(1.,score);
}
struct ThreatNode {
    ThreatPosition position;
    Vec scores;
};
struct ThreatAggregate {
    Vec sum;
    std::unordered_set<State,Hash> represented;
    explicit ThreatAggregate(size_t actions):sum(actions){}
    void add(const State& board,const Vec& scores) {
        if(scores.size()!=sum.size())throw std::runtime_error("Threat action mismatch");
        if(!represented.insert(board).second)return;
        for(size_t i=0;i<sum.size();i++)sum[i]+=scores[i];
    }
    // Uniform weights over distinct represented hypotheses, not a posterior.
    // The common divisor cancels when this vector is normalized for exploration.
    std::optional<Vec> distribution() const {
        if(std::accumulate(sum.begin(),sum.end(),0.)<=0)return {};
        return normalized(sum);
    }
};
inline bool threat_attempt(uint64_t attempt) {
    // Exploration alternates players. Reserve one pair of attempts in every
    // four pairs so both players receive the same one-quarter allocation.
    return (attempt/2)%4==0;
}
}
