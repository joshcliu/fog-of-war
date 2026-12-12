// Request fresh states in addition to surviving paths. The ordinary cold start
// and its RNG sequence are preserved when no matching history survives.
if (in_actual && fresh_floor > wanted) {
    // A carried board can sit outside a compressed belief. Equal set sizes
    // alone cannot prove that every eligible board has already been searched.
    bool novel = represented.size() < belief.states.size();
    if (!novel) {
        for (size_t i = 0; i < belief.states.size(); ++i) {
            if ((i & 1023) == 0) check_time(hard_deadline);
            if (accept(i)) {
                novel = true;
                break;
            }
        }
    }
    if (novel) wanted = std::min(fresh_floor, belief.states.size());
}
