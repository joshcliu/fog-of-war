#include "belief.cpp"
#include "runtime.hpp"
using namespace obscuro;
int main() {
    initialize();
    const auto before=from_fen("4k3/r6r/8/8/8/8/R6R/3QR1K1 w - - 0 1");
    const auto after=from_fen("4k3/7r/8/8/8/8/7R/3QR1K1 w - - 0 1");
    const auto swapped=from_fen("3qr1k1/7r/8/8/8/8/7R/4K3 b - - 0 1");
    const auto equal=from_fen("4k3/r7/8/8/8/8/R7/4K3 w - - 0 1");
    for (double u : {-.99,-.4,0.,.8,.999}) {
        const double expected=.5*exchange_beta*(9./5.)*(10./78.);
        const double measured=std::atanh(exchange_value(after,u))-std::atanh(exchange_value(before,u));
        if (std::abs(expected-measured)>1e-10 || exchange_value(equal,u)!=u ||
            std::abs(exchange_value(swapped,-u)+exchange_value(after,u))>1e-10) return 1;
    }
    if(exchange_value(after,1.)!=1. || exchange_value(before,-1.)!=-1.)return 2;
    std::cout<<"Swap, equal material, clipped lead, endpoints and equal rook trade passed\n";
}
