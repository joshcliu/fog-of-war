#include "belief.cpp"
#include "adaptive.hpp"
#include "snapshot.hpp"
#include <cassert>
using namespace obscuro;
int main(int argc,char** argv) {
    initialize();
    if(argc!=2)throw std::runtime_error("Expected empty test output directory");
    for(bool side:{false,true})for(bool started:{false,true})for(bool pending:{false,true}) {
        Pool p(side,1000000);p.started=started;p.pending=pending;
        p.states.push_back(from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 17 42"));
        p.states.push_back(from_fen("4k3/8/8/8/8/8/7Q~/4K3 b - - 99 83"));
        auto original=p;auto view=observation(p.states[0],side);
        std::stringstream buffer;write_pool(buffer,p,view);auto loaded=read_pool(buffer);
        assert(ordered_pool_equal(p,loaded.first)&&view==loaded.second);
        assert(ordered_pool_equal(p,original));
        RetryCapture c;p.error="deadline";c.remember(p,view,1,2,180,4,"capacity");
        assert(c.saved&&ordered_pool_equal(p,*c.saved));
        // Capturing cannot change input, RNG, or retry outputs.
        auto a=p,b=*c.saved;
        int ca=fb_observe(&a,view.c_str(),0),cb=fb_observe(&b,view.c_str(),0);
        assert(ca==cb&&ordered_pool_equal(a,b));
    }
    for(auto text:{"invalid", "FOW_RETRY_POOL_V1\n1 0 0 1000000 4097\n?"}) {
        bool caught=false;try{std::stringstream stream(text);read_pool(stream);}catch(const std::runtime_error&){caught=true;}
        assert(caught);
    }
    Pool p(true,1000000);p.error="deadline";auto before=p;auto view=observation(p.states[0],true);
    RetryCapture capture;Metrics metrics;capture.remember(p,view,123,2,180,4,"capacity");
    capture.flush(argv[1],metrics);
    assert(capture.done&&!capture.saved&&ordered_pool_equal(before,p));
    std::ifstream saved(std::filesystem::path(argv[1])/"123-white.pool");
    auto loaded=read_pool(saved);assert(ordered_pool_equal(p,loaded.first)&&view==loaded.second);
    capture.remember(p,view,123,3,180,4,"capacity");assert(!capture.saved);
    RetryCapture duplicate;duplicate.remember(p,view,123,2,180,4,"capacity");
    bool refused=false;try{duplicate.flush(argv[1],metrics);}catch(const std::runtime_error&){refused=true;}
    assert(refused);
    std::cout<<"Snapshot state, phase, order, validation and input preservation passed\n";
}
