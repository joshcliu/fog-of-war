#include "allocation.hpp"
#include <cassert>
using fogitos_timing::allocate;

int main() {
    for (const auto policy : {"current", "next", "adaptive"}) {
        for (double bank : {0., 44., 45., 80., 150., 180.})
            for (double slack : {-1., 0., .25, 2.}) {
                auto a = allocate(policy, true, bank, slack, 1, 7);
                double expected = std::min(std::max(0., slack), std::clamp((bank-45.)/105., 0., 1.));
                assert(a.current >= 0 && a.next >= 0 && std::abs(a.current+a.next-expected)<1e-10);
                if (expected>0 && std::string(policy)=="current") assert(a.next==0);
                if (expected>0 && std::string(policy)=="next") assert(a.current==0);
            }
        auto off=allocate(policy, false, 180, 10, 0, 0);
        assert(off.current==0 && off.next==0);
    }
    assert(allocate("adaptive",true,180,10,0,0).next==.5);
    assert(allocate("adaptive",true,180,10,8,8).next>allocate("adaptive",true,180,10,0,8).next);
}
