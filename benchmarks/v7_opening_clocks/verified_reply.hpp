// The solver thread owns this ledger. Expansion threads only read their existing loop deadline.
#pragma once
struct VerifiedReply {
    enum class Mode { off, shadow, play };
    Mode mode = Mode::off;
    std::string prepared;
    bool quiet = false;
    size_t turn = 0;
    double bank = 0.;
    double credit = 0.;
    double spent = 0.;
    double earned = 0.;
    double checked = 0.;
    int first = -1, second = -1, accepted = -1;
    bool sampled_first = false, sampled_second = false;

    void begin(size_t seq, double current_bank, bool same_view, std::string previous) {
        turn = seq;
        bank = current_bank;
        quiet = same_view;
        prepared = std::move(previous);
        first = second = accepted = -1;
        sampled_first = sampled_second = false;
        spent = earned = checked = 0.;
    }

    double allocate(double seconds, double time_left) {
        if (mode == Mode::play && !quiet && turn <= 16 && bank >= 60. && time_left >= 3.) {
            spent = credit;
            credit = 0.;
        }
        return seconds + spent;
    }

    void inspect(double elapsed, const Vec& policy, const std::vector<Move>& actions) {
        if (sampled_second || elapsed < .20) return;
        const auto top = std::max_element(policy.begin(), policy.end());
        const int leader = top != policy.end() && *top >= .80 ? int(top - policy.begin()) : -1;
        if (!sampled_first) {
            sampled_first = true;
            if (elapsed < .30) first = leader;
            return;
        }
        if (elapsed < .40) return;
        sampled_second = true;
        if (elapsed >= .50) return;
        checked = elapsed;
        second = leader;
        if (first >= 0 && first == second && uci(actions.at(second)) == prepared) accepted = second;
    }
};
