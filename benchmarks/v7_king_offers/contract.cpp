// Offline parity executable. The playing worker has no referee input channel.
#include "belief.cpp"
#include "adaptive.hpp"
#include "commitment.hpp"
#include "offer_table.hpp"
#include "king_offer.hpp"

int main() {
    initialize();
    std::string line;
    while(std::getline(std::cin,line)) {
        auto split=line.find('\t');
        if(split==std::string::npos) return 1;
        auto before=from_fen(line.substr(0,split));
        auto after=from_fen(line.substr(split+1));
        auto legal=obscuro::actions(after);
        auto cue=king_offer::offer(before,after,legal);
        obscuro::Metrics out;
        out.set("key",cue?cue->key:-1);
        if(cue) {
            obscuro::Vec native(legal.size(),0.);
            native.at(0)=1.;
            out.fields["mixed"]=obscuro::array_json(king_offer::distribution(*cue,legal,native));
        }
        std::cout<<out.json()<<'\n';
    }
}
