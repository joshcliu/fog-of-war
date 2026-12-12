// Optional move-clock treatment. Both bank and turn count are private inputs.
struct OpeningCredits {
    std::string mode = std::getenv("FOGITOS_PHASE_CLOCK") ? std::getenv("FOGITOS_PHASE_CLOCK") : "ordinary";
    bool pressure = false, affordable = false, withheld = false, granted = false;
    unsigned used = 0;
    std::size_t turn = 0;
    int previous_quiet = 0;
    double bank = 0., belief = 0., delta = 0., target = 0.;

    double allocate(double construction, double loop, double headroom) {
        delta = target = 0.;
        granted = affordable = withheld = false;
        if (turn <= 50 && (mode == "spend" || mode == "both")) {
            target = 30. + 150. * std::pow((50. - turn) / 50., 1.5);
            const double search_cost = .25 + 1.1 * loop;
            const double cost = belief + construction + search_cost;
            delta = std::max(0., std::min({5., bank + 2. - target - cost,
                                          bank - 30. - cost, headroom - search_cost}));
        } else if (turn > 50 && (mode == "trim" || mode == "both")) {
            delta = 1.1 * (std::min(loop, .5) - loop);
        }
        granted = affordable = delta > 0.;
        if (granted) ++used;
        return delta / 1.1;
    }
};
