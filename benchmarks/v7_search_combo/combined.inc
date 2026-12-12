// Start with the screened reply policy and settle the resulting tree for longer.
// Both phases share one clock allowance, including the cost of any overruns.
template<class Record>
ExtraWork spend_combined(Hist history, int ms, Record record) {
    if (ms != 2250 && ms != 2500) throw std::runtime_error("invalid combined budget");
    ExtraWork work;
    if (actual->actions.size() < 2) return work;
    const double start = now();
    const double total = std::clamp((hard_deadline - start - 20.) / 20., 0., ms / 1000.);
    const double reply = total * 2000. / ms;
    if (reply < .025) return work;
    work = spend_extra(history, "reply", 2000, record, reply);
    work.replyBudget = work.budget;
    work.tailBudget = total - work.replyBudget;
    work.replySeconds = work.elapsed;
    work.budget = total;
    const double tailStart = now(), end = start + total;
    double lastPass = 0;
    while (now() + lastPass < end) {
        const double before = now();
        iteration();
        ++work.tailPasses;
        ++work.passes;
        record();
        lastPass = now() - before;
    }
    work.tailSeconds = now() - tailStart;
    work.elapsed = now() - start;
    return work;
}
