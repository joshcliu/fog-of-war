// An experimental, policy-dependent sampled-state leaf heuristic. This is not
// an information-set value function: it has no belief or private-history input.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <stdexcept>
#include <string>

namespace obscuro {
constexpr size_t fog_feature_count=14;
inline const std::array<const char*,fog_feature_count> fog_feature_names{{
    "sf_logit", "tempo", "material", "pawn_advance", "king_escapes",
    "king_ring_pressure", "king_attacked", "stage_sf", "stage_tempo",
    "visibility", "enemy_king_seen", "hidden_material", "hidden_majors",
    "hidden_king_ring_pressure"
}};
using FogFeatures=std::array<double,fog_feature_count>;

inline U fog_attackers(const State& s,int square,bool side) {
    U own=s.colors[side];
    return own & ((pawns[!side][square]&s.pieces[0]) |
        (knights[square]&s.pieces[1]) | (kings[square]&s.pieces[5]) |
        (slides(square,s.occupied(),true,false)&(s.pieces[2]|s.pieces[4])) |
        (slides(square,s.occupied(),false,true)&(s.pieces[3]|s.pieces[4])));
}

// Features are white-minus-black. Color exchange plus rank reflection negates
// every feature, so the model cannot acquire a spurious permanent white bias.
// During live search s is a sampled hypothesis, never the referee's true board.
inline FogFeatures fog_features(const State& s,double sf_white) {
    constexpr std::array<double,6> piece_value{{1.,3.2,3.3,5.,9.,0.}};
    struct Side {
        double material=0.,advance=0.,escapes=0.,pressure=0.,attacked=0.;
        double coverage=0.,king_seen=0.,hidden=0.,hidden_major=0.,hidden_pressure=0.;
    };
    std::array<Side,2> data;
    std::array<U,2> views{{visible(s,false),visible(s,true)}};
    for(bool side:{false,true}) {
        auto& d=data[side];U own=s.colors[side],enemy=s.colors[!side];
        d.coverage=__builtin_popcountll(views[side])/64.;
        for(int p=0;p<5;p++) {
            U pieces=s.pieces[p]&own;
            d.material+=piece_value[p]*__builtin_popcountll(pieces);
            double hidden=piece_value[p]*__builtin_popcountll(pieces&~views[!side]);
            d.hidden+=hidden;if(p==3||p==4)d.hidden_major+=hidden;
            if(p==0)while(pieces) {
                int square=pop(pieces),rank=side?square/8:7-square/8;
                d.advance+=std::clamp(rank-1,0,5)/40.;
            }
        }
        U king=s.pieces[5]&own,other_king=s.pieces[5]&enemy;
        d.king_seen=bool(other_king&views[side]);
        if(king) {
            int square=__builtin_ctzll(king);d.attacked=attacked(s,square,!side);
            U targets=kings[square]&~own&~other_king;
            while(targets) {
                int to=pop(targets);State copy=s;copy.turn=side;
                State child=::apply(copy,Move{square,to});
                d.escapes+=!attacked(child,to,!side);
            }
            d.escapes/=8.;
        }
        if(other_king) {
            U ring=kings[__builtin_ctzll(other_king)];
            while(ring) {
                U attackers=fog_attackers(s,pop(ring),side);
                d.pressure+=bool(attackers);
                d.hidden_pressure+=bool(attackers&~views[!side]);
            }
            d.pressure/=8.;d.hidden_pressure/=8.;
        }
    }
    const auto& w=data[true];const auto& b=data[false];
    double sf=std::clamp(sf_white,-0.999329299739067,0.999329299739067);
    double sf_logit=2.*std::atanh(sf),tempo=s.turn?1.:-1.;
    double stage=std::clamp((w.material+b.material)/80.,0.,1.);
    return {{sf_logit,tempo,(w.material-b.material)/40.,w.advance-b.advance,
        w.escapes-b.escapes,w.pressure-b.pressure,b.attacked-w.attacked,
        stage*sf_logit,stage*tempo,w.coverage-b.coverage,w.king_seen-b.king_seen,
        (w.hidden-b.hidden)/40.,(w.hidden_major-b.hidden_major)/19.,
        w.hidden_pressure-b.hidden_pressure}};
}

struct FogValueModel {
    FogFeatures weights{};
    double blend=0.;
    static FogValueModel load(const std::string& path,double blend=0.15) {
        if(!std::isfinite(blend)||blend<0.||blend>0.25)
            throw std::runtime_error("Fog value blend must be in [0, 0.25]");
        std::ifstream in(path);std::string magic,name;size_t count=0;
        if(!(in>>magic>>count)||magic!="fog-value-v1"||count!=fog_feature_count)
            throw std::runtime_error("Invalid fog value model header");
        FogValueModel model;model.blend=blend;
        for(size_t i=0;i<count;i++) {
            if(!(in>>name>>model.weights[i])||name!=fog_feature_names[i]||
               !std::isfinite(model.weights[i])||std::abs(model.weights[i])>100.)
                throw std::runtime_error("Invalid fog value model coefficient");
        }
        if(in>>name)throw std::runtime_error("Trailing fog value model data");
        return model;
    }
    double predict(const State& state,double sf_white) const {
        if(blend==0.)return sf_white;
        auto features=fog_features(state,sf_white);double logit=0.;
        for(size_t i=0;i<features.size();i++)logit+=weights[i]*features[i];
        double learned=std::tanh(logit/2.);
        return (1.-blend)*sf_white+blend*learned;
    }
};
}
