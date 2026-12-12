// Included in Evaluator. A rejected prefix can mutate Stockfish's private hash
// table even when its scores were never published. Rebuild that exact UCI state
// before the next uncached request, and check every replayed score.
    struct Request {
        State state;
        int multi;
        uint64_t receipt;
    };
    bool track_requests = false, journal_full = false, restoring = false;
    bool provisional = false, touched_engine = false, cache_cleared = false;
    uint64_t receipt = 1, saved_receipt = 1, saved_calls = 0, saved_castles = 0;
    size_t saved_size = 0;
    double journal_seconds = 0., saved_seconds = 0., restore_seconds = 0.;
    size_t restores = 0, rolled_back = 0;
    std::vector<Request> journal;
    std::vector<std::string> inserted_keys;
    std::vector<std::pair<std::string,std::string>> inserted_moves;
    decltype(cache) before_clear;

    static uint64_t score_receipt(const std::map<std::string,double>& scores) {
        uint64_t h = 1469598103934665603ULL;
        for (const auto& [move, value] : scores) {
            for (unsigned char c : move) h = (h ^ c) * 1099511628211ULL;
            uint64_t bits; std::memcpy(&bits, &value, sizeof(bits));
            h = (h ^ bits) * 1099511628211ULL;
        }
        return h;
    }
    std::map<std::string,double> analyse(State state, int multi, double end) {
        if (!track_requests) return raw_analyse(state, multi, end);
        if (restoring) {
            const double start = now();
            const auto count = calls;
            try {
                for (const auto& r : journal) {
                    auto scores = raw_analyse(r.state,r.multi,end);
                    if (score_receipt(scores) != r.receipt)
                        throw std::logic_error("Stockfish replay diverged");
                }
                restoring = false; ++restores;
            } catch (...) {
                shutdown(); calls=count; restore_seconds += now()-start; throw;
            }
            calls=count; restore_seconds += now()-start;
        }
        check_time(end);
        if (provisional) touched_engine = true;
        const double start = now();
        std::map<std::string,double> scores;
        try { scores = raw_analyse(state,multi,end); }
        catch (...) {
            if (!provisional) {
                shutdown(); journal.clear(); journal_full=false; journal_seconds=0.;
            }
            throw;
        }
        const auto h = score_receipt(scores);
        const auto fen = to_fen(state);
        for (unsigned char c : fen) receipt=(receipt ^ c)*1099511628211ULL;
        receipt=((receipt ^ multi)*1099511628211ULL ^ h)*1099511628211ULL;
        // Only retain an epoch that could be restored within the admission bound.
        journal_seconds += now()-start;
        if (!journal_full) {
            if (journal.size() == 65536 || journal_seconds > 12.) journal_full=true;
            else journal.push_back({state,multi,h});
        }
        return scores;
    }
    bool can_stage(double bank) const {
        return track_requests && !journal_full && !restoring && !provisional
            && journal_seconds < std::min(12.,bank*.10);
    }
    void begin_prefix() {
        if (provisional || journal_full || restoring) throw std::logic_error("invalid prefix start");
        saved_size=journal.size(); saved_seconds=journal_seconds; saved_receipt=receipt;
        saved_calls=calls; saved_castles=castle_fallbacks;
        provisional=true; touched_engine=false;
    }
    void clear_score_cache() {
        if (provisional && !cache_cleared) {
            before_clear.swap(cache); cache_cleared=true;
        } else cache.clear();
    }
    void finish_prefix(bool publish) {
        if (!provisional) return;
        if (!publish) {
            if (cache_cleared) cache.swap(before_clear);
            for (const auto& [key,move] : inserted_moves) cache.at(key).erase(move);
            for (const auto& key : inserted_keys) cache.erase(key);
            journal.resize(saved_size); journal_full=false; journal_seconds=saved_seconds;
            calls=saved_calls; castle_fallbacks=saved_castles; receipt=saved_receipt;
            if (touched_engine) { shutdown(); restoring=!journal.empty(); }
            ++rolled_back;
        }
        provisional=false; touched_engine=false; cache_cleared=false;
        before_clear.clear(); inserted_keys.clear(); inserted_moves.clear();
    }
