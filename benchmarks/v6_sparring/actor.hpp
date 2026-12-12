// Research policy acting only on search-supported choices and the actor's own root histories.
#pragma once
#include <fstream>

namespace obscuro::sparring {
constexpr size_t width=7;
using Features=std::array<double,width>;
struct Actor {
    Features weights{};
    bool enabled=false;
    uint64_t seed=0;

    void load(const char* path,uint64_t worker_seed) {
        if (!path) return;
        std::ifstream in(path);
        std::string header, extra;
        if (!(in>>header) || header!="fogitos-response-actor-v1")
            throw std::runtime_error("Unknown sparring policy");
        for(auto& w:weights)
            if (!(in>>w) || !std::isfinite(w)) throw std::runtime_error("Invalid sparring coefficient");
        if (in>>extra) throw std::runtime_error("Unexpected sparring coefficients");
        seed=worker_seed;
        enabled=true;
    }

    // Features 0..1 are native leader and strategic utility. The remaining
    // features are expectations across the same sampled roots for every action.
    void world(const State& position, Move move, Features& x) const {
        const bool us=position.turn;
        const State child=::apply(position,move);
        U enemy_king=child.pieces[5]&child.colors[!us];
        if (!enemy_king) return;
        if (!survived(child,us)) { x[2]+=1.; return; }
        const bool direct=attacked(child,__builtin_ctzll(enemy_king),us);
        x[3]+=direct;
        x[6]+=(visible(child,!us)&bit(move.to))==0;
        int total=0, failed=0;
        moves(child,!us,[&](Move reply){
            State next=::apply(child,reply);
            ++total;
            if (!survived(next,!us)) ++failed;
        });
        if(total) x[direct?4:5]+=double(failed)/total;
    }

    Move choose(const Agent& agent,Move native,Metrics& stats,double hard_deadline) const {
        const double start=now();
        const double until=std::min(hard_deadline-.02,start+.02);
        stats.text("sparringNative",uci(native));
        if (!agent.search->actual || now()>=until) return native;
        const auto& info=*agent.search->actual;
        size_t first=info.actions.size();
        std::vector<size_t> idx;
        for(size_t i=0;i<info.actions.size();++i){
            if (!std::isfinite(info.utilities[i])) return native;
            if (uci(info.actions[i])==uci(native)) first=i;
            else idx.push_back(i);
        }
        if(first==info.actions.size() || idx.empty()) return native;
        std::sort(idx.begin(),idx.end(),[&](size_t a,size_t b){
            if(info.utilities[a]!=info.utilities[b]) return info.utilities[a]>info.utilities[b];
            return uci(info.actions[a])<uci(info.actions[b]);
        });
        std::vector<size_t> menu{first};
        for(auto i:idx){
            if(menu.size()==3 || info.utilities[i]<info.utilities[first]-.12)break;
            menu.push_back(i);
        }
        if(menu.size()==1)return native;
        std::vector<const State*> boards;
        Vec cumulative;
        size_t inspected=0;
        double mass=0.;
        for(const auto& group:agent.search->groups)for(size_t i=0;i<group.roots.size();++i){
            if((++inspected&63)==0 && now()>=until)return native;
            const auto& node=group.roots[i].node;
            double w=group.reach*group.chance[i];
            if(node->histories[agent.side]!=agent.history || node->info!=agent.search->actual || !(w>0.))continue;
            mass+=w;cumulative.push_back(mass);boards.push_back(&node->board);
        }
        if(!std::isfinite(mass) || mass<=0.) return native;
        // Component streams leave the equilibrium solver's RNG untouched.
        RNG rng(seed^(uint64_t(agent.own_moves+1)*0x9e3779b97f4a7c15ULL));
        const size_t samples=16;
        const double offset=std::generate_canonical<double,53>(rng);
        std::vector<Features> features(menu.size(),Features{});
        for(size_t s=0;s<samples;++s){
            auto it=std::upper_bound(cumulative.begin(),cumulative.end(),mass*(s+offset)/samples);
            auto j=std::min(size_t(it-cumulative.begin()),boards.size()-1);
            for(size_t a=0;a<menu.size();++a){
                if(now()>=until)return native;
                world(*boards[j],info.actions[menu[a]],features[a]);
            }
        }
        Vec logits;
        for(size_t a=0;a<menu.size();++a){
            Features& x=features[a];
            x[0]=a==0; x[1]=info.utilities[menu[a]]-info.utilities[first];
            for(size_t k=2;k<width;++k)x[k]/=samples;
            logits.push_back(x[0]+4.*x[1]+std::inner_product(x.begin(),x.end(),weights.begin(),0.));
        }
        const double max_logit=*std::max_element(logits.begin(),logits.end());
        for(auto& z:logits)z=std::exp(z-max_logit);
        Vec soft=normalized(logits), probs=soft;
        for(auto& z:probs)z*=.5;
        probs[0]+=.5;
        if(now()>=until)return native;
        const size_t selected=draw(probs,rng);
        Metrics menu_data;
        Vec grad(width);
        for(size_t a=0;a<menu.size();++a){
            for(size_t k=0;k<width;++k)
                grad[k]+=(int(a==selected)-soft[a])*features[a][k];
            menu_data.fields[uci(info.actions[menu[a]])]=array_json(Vec(features[a].begin(),features[a].end()));
        }
        for(auto& d:grad)d*=.5*soft[selected]/probs[selected];
        stats.fields["sparringFeatures"]=menu_data.json();
        stats.fields["sparringGradient"]=array_json(grad);
        stats.set("sparringProbability",probs[selected]);
        stats.set("sparringChoices",menu.size());
        stats.set("sparringSeconds",now()-start);
        return info.actions[menu[selected]];
    }
};
}
