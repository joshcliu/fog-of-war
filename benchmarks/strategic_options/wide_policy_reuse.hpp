// Score a fixed private continuation with the same full defensive-reply leaf as the solver.
extern "C" int fr_policy_values(const char* const* fens, const int* moves, int n, const double* odds,
                                const double* head, double seconds, double* out) {
    using namespace options;
    try {
        Budget budget(seconds);
        for (int i=0;i<n;++i) {
            budget.check();
            const State s=from_fen(fens[i]);
            const auto possible=menu(s);
            const auto played=std::find_if(possible.begin(),possible.end(),[&](Move m){return key(m)==moves[i];});
            if (played==possible.end()) return -1;
            out[i]=leaf(::apply(s,*played),s.turn,odds,head);
        }
        return 1;
    } catch (const TimedOut&) {return 0;} catch (const std::exception&) {return -1;}
}

