#pragma once
#include "features.hpp"
#include <fstream>

namespace preference {
struct Selector {
    Features mean{}, scale{}, coefficient{};
    double intercept=0;
    bool enabled=false, considered=false, awaiting_feedback=false;
    int first_ply=0;

    explicit Selector(const char* path, uint64_t seed, bool white) {
        if (!path || !*path) return;
        std::ifstream in(path);
        std::string field;
        if (!(in>>field>>intercept) || field!="FOGITOS_PREFERENCE_V1" || !std::isfinite(intercept))
            throw std::runtime_error("invalid preference model header");
        for(size_t i=0;i<mean.size();i++)
            if (!(in>>mean[i]>>scale[i]>>coefficient[i]) || !std::isfinite(mean[i]) ||
                !std::isfinite(scale[i]) || scale[i]<=0 || !std::isfinite(coefficient[i]))
                throw std::runtime_error("invalid preference coefficient");
        if (in>>field) throw std::runtime_error("trailing preference model data");
        const int starts[]={10,24,40};
        first_ply=starts[seed%3]+int(!white);
        enabled=true;
    }

    std::string choose(const Agent& agent,Move native,int current_ply,double deadline,Metrics& metrics) {
        const std::string original=uci(native);
        if (considered || current_ply<first_ply || current_ply>first_ply+5) return original;
        const double start=now(), cutoff=deadline-.010;
        if (start>=cutoff) return original;
        lab::alternative(agent,native,metrics);
        auto other=metrics.fields.find("pairAlternative");
        if (other==metrics.fields.end()) return original;
        const std::string alternate=other->second.substr(1,other->second.size()-2);
        const double gap=std::stod(metrics.fields.at("pairOtherUtility"))-std::stod(metrics.fields.at("pairNativeUtility"));
        WeightedBoards roots;
        size_t count=0;
        for (const auto& group:agent.search->groups) {
            for (size_t i=0;i<group.roots.size();i++) {
                if ((count++%32)==0 && now()>=cutoff) {
                    metrics.text("preferenceSkip","deadline");return original;
                }
                const auto& node=group.roots[i].node;
                if (node->histories[agent.side]==agent.history)
                    roots[to_fen(node->board)]+=group.reach*group.chance[i];
            }
        }
        const auto x=encode(roots,native,parse_move(alternate),gap,current_ply,cutoff);
        if (!x || now()>=cutoff) {
            metrics.text("preferenceSkip",now()>=cutoff?"deadline":"unusable pair");return original;
        }
        double prediction=intercept;
        for(size_t i=0;i<x->size();i++) prediction+=coefficient[i]*((*x)[i]-mean[i])/scale[i];
        if (!std::isfinite(prediction)) throw std::runtime_error("nonfinite preference score");
        considered=true;
        awaiting_feedback=true;
        metrics.text("preferenceNative",original);
        metrics.set("preferencePrediction",prediction);
        metrics.set("preferenceSeconds",now()-start);
        return prediction>.05?alternate:original;
    }
};
} // namespace preference
