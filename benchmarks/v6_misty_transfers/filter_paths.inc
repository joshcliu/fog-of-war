// Decision audit. This runs after the normal worker has published its local choice.
if (bot && !prefix && !empty && bot->belief.states.size() <= audit_limit) {
    auto board_key = [](const State& s) {
        return std::tie(s.pieces, s.colors, s.promoted, s.rights, s.halfmove, s.fullmove, s.ep, s.turn);
    };
    for (bool canonical : {false, true}) {
        Agent cold(side, opt);
        cold.belief.states = bot->belief.states;
        if (canonical) {
            std::sort(cold.belief.states.begin(), cold.belief.states.end(),
                      [&](const State& a, const State& b) { return board_key(a) < board_key(b); });
        }
        for (const auto& token : private_tokens)
            cold.history = cold.recall.append(cold.history, token);
        auto decision = cold.search->solve(cold.belief, cold.history, 1., opt.rounds, false, now()+45.);
        const std::string key = canonical ? "canonical" : "cold";
        m.text(key+"Move", uci(decision.first));
        m.fields[key+"Strategy"] = decision.second.fields.at("strategy");
        m.set(key+"Carried", cold.search->carried);
    }
}
