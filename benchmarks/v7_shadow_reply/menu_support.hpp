// A completed search can choose a move even when the feature reader has
// no positive-weight root attached to that particular solver information set.
#pragma once
namespace shadow_reply {
struct Support {
    size_t histories = 0;
    size_t linked = 0;
    double mass = 0.;
};
template<class Search>
Support menu_support(const Search& search) {
    Support support;
    for (const auto& group : search.groups) {
        for (size_t i = 0; i < group.roots.size(); ++i) {
            const auto& node = group.roots[i].node;
            if (node->histories[search.me] == search.actual->identity.second)
                ++support.histories;
            if (node->info != search.actual) continue;
            ++support.linked;
            const double w = group.prior * group.chance.at(i);
            if (!std::isfinite(w) || w < 0.)
                throw std::runtime_error("shadow reply: invalid root weight");
            support.mass += w;
        }
    }
    return support;
}
}
