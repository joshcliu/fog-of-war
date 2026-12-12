// Calibration is in nanoseconds per generated successor, measured on frozen v7.
struct EarnedLedger {
    std::string mode;
    double balance=0., credited=0., charged=0.;

    explicit EarnedLedger(const char* selected):mode(selected?selected:"off") {
        if(mode!="off" && mode!="immediate" && mode!="gated" && mode!="directed")
            throw std::runtime_error("Invalid earned search mode");
    }
    void observe(uint64_t generated, size_t retained, bool overflow, double elapsed) {
        if(mode=="off" || generated<1000000 || elapsed<.25) return;
        const bool dense=overflow || double(retained)/generated>=.1;
        const double reference=generated*(dense?363e-9:110e-9);
        const double amount=std::clamp(reference-elapsed,0.,.25*elapsed);
        balance+=amount;
        credited+=amount;
    }
    double allowance(double runway) const {
        if(mode=="off") return 0.;
        const double limit=std::min({1.,balance,runway-20.});
        return limit>=.1 ? limit : 0.;
    }
    void charge(double elapsed) {
        balance-=elapsed;
        charged+=elapsed;
    }
};

struct SearchDebit {
    EarnedLedger& ledger;
    double start;
    ~SearchDebit(){ledger.charge(now()-start);}
};
