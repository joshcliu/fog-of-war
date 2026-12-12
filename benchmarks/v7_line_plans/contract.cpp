#include "belief.cpp"
#include "adaptive.hpp"
#include "commitment.hpp"
#include "line.hpp"

int main() {
    initialize();
    for(bool white:{true,false}) {
        const char* own=white?"4k3/8/8/4N3/8/8/8/4R2K b - - 0 1":"4r2k/8/8/8/4n3/8/8/4K3 w - - 0 1";
        const char* enemy=white?"4k3/8/8/4n3/8/8/8/4R2K b - - 0 1":"4r2k/8/8/8/4N3/8/8/4K3 w - - 0 1";
        const char* direct=white?"4k3/8/8/8/8/8/8/4R2K b - - 0 1":"4r2k/8/8/8/8/8/8/4K3 w - - 0 1";
        const char* visible=white?"4k3/8/8/4N3/8/8/8/r3R2K b - - 0 1":"R3r2k/8/8/8/4n3/8/8/4K3 w - - 0 1";
        auto x=line_plans::geometry(from_fen(own),white);
        auto y=line_plans::geometry(from_fen(enemy),white);
        auto z=line_plans::geometry(from_fen(direct),white);
        auto v=line_plans::geometry(from_fen(visible),white);
        if(x.prepared<.75 || x.pinned>.25 || y.pinned<.75 || y.prepared>.25 ||
           z.prepared!=1. || z.pinned!=1. || v.prepared!=0. || v.pinned!=0.)return 1;
    }
    std::cout<<"Eight mirrored line, blocker and defender-sight fixtures passed.\n";
}
