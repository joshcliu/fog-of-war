// Read-only action features. Every world and private history belongs to the acting search.
namespace target_response {
using namespace obscuro;
inline Metrics menu(Agent& bot) {
    Search& search = *bot.search;
    auto info = search.actual;
    if (!info || info->identity != Identity{search.me, bot.history})
        throw std::runtime_error("target response: stale history");
    Metrics output, rows;
    constexpr double piece_value[] = {1., 3., 3., 5., 9., 0.};
    for (size_t i = 0; i < info->actions.size(); ++i) {
        Move m = info->actions[i];
        double mass = 0., value = 0., hidden = 0., gain = 0., losing = 0., winning = 0., squared = 0.;
        for (auto& group : search.groups) {
            for (size_t j = 0; j < group.roots.size(); ++j) {
                auto node = group.roots[j].node;
                if (node->info != info) continue;
                double w = group.prior * group.chance[j];
                if (w <= 0.) continue;
                auto after = node->children.at(i);
                double v = after->value;
                mass += w;
                value += w*v;
                squared += w*v*v;
                hidden += w * ((visible(after->board, !search.me) & bit(m.to)) == 0);
                auto captured = node->board.kind(m.to);
                if (captured >= 0 && (node->board.colors[!search.me] & bit(m.to)))
                    gain += w * piece_value[captured];
                else if (m.to == node->board.ep && node->board.kind(m.from) == 0 && m.from%8 != m.to%8)
                    gain += w;
                if (after->terminal && v < 0.) losing += w;
                if (after->terminal && v > 0.) winning += w;
            }
        }
        if (mass <= 0.) throw std::runtime_error("target response: empty root prior");
        double mean = value/mass;
        Vec features{info->utilities.at(i), mean, std::sqrt(std::max(0., squared/mass-mean*mean)),
                     hidden/mass, gain/(9.*mass), losing/mass, winning/mass};
        rows.fields[uci(m)] = array_json(features);
    }
    output.fields["menu"] = rows.json();
    return output;
}
}
