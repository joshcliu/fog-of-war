// The supervisor supplies how many of the previous two accepted decisions had
// a completed update costing at most the increment. One instance survives solver resets.
struct OpeningCredits {
    bool pressure = false;
    unsigned used = 0;
    std::size_t turn = 0;
    int previous_quiet = 0;
    double bank = 0., belief = 0.;
    bool affordable = false;
    bool withheld = false;
    bool granted = false;

    double allocate(double construction, double loop, double headroom) {
        affordable = withheld = granted = false;
        if (turn < 5 || turn > 30) return 0.;
        const auto released = std::min<std::size_t>(12, (turn - 3) / 2);
        if (used >= released) return 0.;
        const double remaining_cost = .25 + 1.1 * loop + 2.;
        affordable = bank - belief - construction - remaining_cost >= 90.
                  && headroom > remaining_cost;
        if (!affordable) return 0.;
        withheld = pressure && (previous_quiet < 2 || belief > 2.);
        if (withheld) return 0.;
        ++used;
        granted = true;
        return 2. / 1.1;
    }
};
