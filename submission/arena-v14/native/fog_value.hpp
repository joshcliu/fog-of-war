// Leaf value learned from the results of fog games. Written by fast_eval/fogvalue_install.py; weights fitted by
// fog_value/fit3.py. Read there what the numbers are.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace obscuro {
constexpr int fog_terms=39;
inline constexpr double fog_weights[2][fog_terms]={{0.584561,-0.0650663,0.0751722,0.937899,-0.982819,0.0382048,0.252777,0.713956,0.510036,1.33659,2.04409,-0.164989,-0.966858,-0.606415,-1.4264,-1.87312,0.132209,-0.434465,-0.148075,0.185488,-0.00317806,0.259145,0.026078,-0.0410865,-0.0567359,-0.132883,-0.87774,-0.118092,0.118322,0.938067,0.0822884,8.77592e-05,0.0122094,-0.272839,-0.389085,0.265768,0.222109,0.020333,-0.0683731},{0.669217,-0.0790433,0.0646138,0.91734,-0.951971,0,0.246379,0.616896,0.418128,1.18216,1.70042,-0.146462,-0.872948,-0.491476,-1.25075,-1.5741,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0}};

inline U fog_attack_map(const State& s,bool side) {
    const U own=s.colors[side],occupied=s.occupied();U out=0;
    for(U b=s.pieces[0]&own;b;)out|=pawns[side][pop(b)];
    for(U b=s.pieces[1]&own;b;)out|=knights[pop(b)];
    for(U b=s.pieces[2]&own;b;)out|=slides(pop(b),occupied,true,false);
    for(U b=s.pieces[3]&own;b;)out|=slides(pop(b),occupied,false,true);
    for(U b=s.pieces[4]&own;b;)out|=slides(pop(b),occupied,true,true);
    for(U b=s.pieces[5]&own;b;)out|=kings[pop(b)];
    return out;
}

// The terms for the side to move, from the engine's value for that side.
inline std::array<double,fog_terms> fog_value_terms(const State& s,double value) {
    std::array<double,fog_terms> x{};
    const bool m=s.turn,o=!m;
    auto count=[](U b){return double(__builtin_popcountll(b));};
    const double v=std::max(-.9993,std::min(.9993,value)),lg=2.*std::atanh(v);
    const U mine=s.colors[m],theirs=s.colors[o],vo=::visible(s,m),vt=::visible(s,o),ao=fog_attack_map(s,m),at=fog_attack_map(s,o);
    static constexpr double price[5]={1.,3.,3.,5.,9.};
    double men=0.;
    for(int p=0;p<5;p++)men+=price[p]*count(s.pieces[p]&(mine|theirs));
    const double stage=men/78.,lg2=std::max(-2.,std::min(2.,lg));
    x[0]=lg;x[1]=1.;x[2]=stage;x[3]=lg2;x[4]=lg2*stage;x[5]=lg*(count(vo)+count(vt))/60.;
    for(int p=0;p<5;p++){x[6+p]=count(s.pieces[p]&mine)-count(s.pieces[p]&theirs);x[11+p]=x[6+p]*stage;}
    const U king=s.pieces[5]&mine,other=s.pieces[5]&theirs;
    if(king){
        const int k=__builtin_ctzll(king);const U occupied=s.occupied();
        const U attackers=((pawns[m][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|
            (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|(slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;
        if(attackers){if(attackers&vo){x[16]=1.;x[19]=lg;}else{x[17]=1.;x[18]=lg;}}
    }
    x[20]=(count(vo)-count(vt))/10.;x[21]=x[20]*stage;
    for(int p=0;p<6;p++)x[22+p]=count(s.pieces[p]&mine&vt)-count(s.pieces[p]&theirs&vo);
    x[28]=x[27]*stage;x[29]=x[26]*stage;
    for(int p=0;p<5;p++)x[30+p]=count(s.pieces[p]&mine&at&~ao)-count(s.pieces[p]&theirs&ao&~at);
    x[35]=x[34]*stage;x[36]=x[33]*stage;
    if(king&&other)x[37]=count(kings[__builtin_ctzll(king)]&at)-count(kings[__builtin_ctzll(other)]&ao);
    x[38]=x[37]*stage;
    return x;
}

// `value`: the engine's, for `me`. `form` 1 = all terms, 2 = no fog terms. `paid`: our unseen attack on the king of the
// side to move is already paid for elsewhere.
inline double fog_value(const State& s,bool me,double value,double blend,int form,bool paid) {
    const double sign=s.turn==me?1.:-1.;
    auto x=fog_value_terms(s,value*sign);
    if(paid&&s.turn!=me)x[17]=x[18]=0.;
    const double* w=fog_weights[form==2?1:0];double z=0.;
    for(int i=0;i<fog_terms;i++)z+=w[i]*x[i];
    const double learned=sign*std::tanh(.5*z);
    return std::max(-.999,std::min(.999,(1.-blend)*value+blend*learned));
}
}
