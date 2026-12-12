// The driver is compiled after the frozen filter and its experimental copy.
#include <iostream>
#include <iomanip>

int main(int argc, char** argv) {
    if (argc != 5) return 2;
    initialize();
    const bool white = std::string(argv[1]) == "white";
    const size_t capacity = std::stoull(argv[2]);
    Pool ref(white,capacity), fast(white,capacity);
    for (auto pool : {&ref,&fast}) {
        pool->overflow_sample = std::stoull(argv[3]);
        pool->spare_limit = pool->overflow_sample;
        pool->overflow_seed = 99131;
    }
    int sequence = std::stoi(argv[4]);
    std::string input;
    while (std::getline(std::cin,input)) {
        if (input.rfind("fen ",0)==0) {
            const auto state = from_fen(input.substr(4));
            ref.states = fast.states = {state};
            ref.started = fast.started = true;
            ref.pending = fast.pending = false;
            continue;
        }
        if (input.rfind("move ",0)==0) {
            for (auto pool : {&ref,&fast})
                if (fb_move(pool,input.c_str()+5)) throw std::runtime_error(pool->error);
            continue;
        }
        if (input.size()!=64) throw std::runtime_error("invalid private observation");
        if (ref.states.size()>8192) break;
        const bool enemy = ref.started && !ref.pending;
        const auto parents = ref.states.size();
        int r0=0,r1=0;
        double t0=0.,t1=0.;
        skipped=0;
        for (int pass=0;pass<2;++pass) {
            auto start=Clock::now();
            if ((pass+sequence)%2==0) {
                r0=fb_observe(&ref,input.c_str(),0.);
                t0=std::chrono::duration<double>(Clock::now()-start).count();
            } else {
                r1=filtered_observe(&fast,input.c_str(),0.);
                t1=std::chrono::duration<double>(Clock::now()-start).count();
            }
        }
        ++sequence;
        if (r0!=r1 || ref.error!=fast.error || ref.states!=fast.states ||
            ref.spare_boards!=fast.spare_boards || ref.overflow_updates!=fast.overflow_updates ||
            ref.generated!=fast.generated || ref.started!=fast.started || ref.pending!=fast.pending)
            throw std::runtime_error("private update mismatch");
        std::cout<<std::setprecision(12)<<enemy<<' '<<parents<<' '<<ref.generated<<' '
                 <<skipped<<' '<<ref.states.size()<<' '<<ref.overflow_updates<<' '
                 <<t0<<' '<<t1<<' '<<r0<<'\n';
        if (r0) break;
    }
}
