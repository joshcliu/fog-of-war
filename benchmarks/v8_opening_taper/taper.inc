// Work allowances use spendable seconds after the belief update and supervisor reserve.
bool bank_taper = false, trace_returns = false, taper_census = false, taper_stopped = false;
double spendable = 0., root_allowance = 0., root_stop = 0., refinement = 0., prep = 0.;
double seconds_per_board = .002;
void plan_taper(size_t positions, double start) {
    const double fraction = std::min(1., spendable / 180.);
    root_allowance = .5 * spendable * fraction;
    root_stop = start + root_allowance;
    const auto ordinary = std::min(positions, min_worlds);
    // Under a tight clock keep the original tactical draw if even the ordinary
    // root count is unlikely to fit in the broad search allocation.
    taper_census = root_allowance >= ordinary * seconds_per_board;
    refinement = 1. + 3. * fraction;
    prep = .60 * fraction;
    taper_stopped = false;
}
