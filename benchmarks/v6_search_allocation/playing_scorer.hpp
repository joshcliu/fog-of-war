// Research-only CPU inference for the private, mid-search computation selector.
#pragma once
#include <fstream>

namespace obscuro::allocation_policy {
struct Scorer {
    static constexpr size_t width = 16;
    std::array<double, width> weights{};
    double margin = 0., intercept = 0., bank = 0.;
    int own_moves = 0;
    bool loaded = false, enabled = false;

    void load(const char* path) {
        if (!path) return;
        std::ifstream in(path);
        std::string version, extra;
        if (!(in >> version >> margin >> intercept) || version != "fogitos-allocation-ridge-v1"
            || !std::isfinite(margin) || !std::isfinite(intercept) || margin < 0.)
            throw std::runtime_error("Invalid allocation model header");
        for (auto& w : weights)
            if (!(in >> w) || !std::isfinite(w)) throw std::runtime_error("Invalid allocation weight");
        if (in >> extra) throw std::runtime_error("Trailing allocation model data");
        loaded = true;
    }

    template<class Info>
    std::string choose(const Info& info, double remaining, Vec& predictions) const {
        const auto& p = info.rm.strategy;
        const auto& u = info.utilities;
        if (p.size() < 2 || remaining <= 0.) return "native";
        size_t leader = 0;
        auto better = [&](const Vec& scores, size_t a, size_t b) {
            return scores[a] > scores[b] || (scores[a] == scores[b] && uci(info.actions[a]) < uci(info.actions[b]));
        };
        double mass = 0., mean = 0., visits = 0., entropy = 0.;
        for (size_t i = 0; i < p.size(); ++i) {
            if (!std::isfinite(p[i]) || !std::isfinite(u[i]) || p[i] < 0.) return "native";
            mass += p[i]; mean += p[i]*u[i]; visits += info.selected[i];
            if (p[i] > 0.) entropy -= p[i]*std::log(p[i]);
            if (better(p, i, leader)) leader = i;
        }
        if (std::abs(mass-1.) > 1e-6) return "native";
        size_t challenger = leader == 0 ? 1 : 0;
        for (size_t i = 0; i < p.size(); ++i)
            if (i != leader && better(u, i, challenger)) challenger = i;
        const double best = *std::max_element(u.begin(), u.end());
        for (auto i : {leader, challenger}) {
            const double var = info.m2[i]/info.count[i];
            if (!std::isfinite(var) || var < 0.) return "native";
            std::array<double, width> x{
                double(p.size()), double(own_moves), bank, remaining, entropy,
                std::log1p(visits), p[leader], p[challenger], u[challenger]-u[leader],
                double(i==leader), p[i], u[i]-mean, u[i]-best,
                info.selected[i]/std::max(1.,visits), std::log1p(info.selected[i]), var};
            double value = std::inner_product(x.begin(), x.end(), weights.begin(), intercept);
            if (!std::isfinite(value)) return "native";
            predictions.push_back(value);
        }
        const size_t index = predictions[1] > predictions[0] ? 1 : 0;
        if (predictions[index] <= margin) return "native";
        return index == 0 ? "leader" : "challenger";
    }
};
inline Scorer model;
}
