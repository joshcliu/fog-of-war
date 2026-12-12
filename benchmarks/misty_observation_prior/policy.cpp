// Call the existing, fixed native visible-observation opponent model directly.
#include "../../native/belief.cpp"
#include "../../native/knowledge.hpp"

int main() {
    initialize(); std::cout << std::setprecision(17);
    std::string line;
    while(std::getline(std::cin,line)) {
        if(line.empty()) continue;
        State board=from_fen(line); auto list=obscuro::actions(board);
        auto scores=list.empty()?obscuro::Vec{}:obscuro::visible_policy(board,list);
        auto probabilities=list.empty()?obscuro::Vec{}:obscuro::opponent_policy(board,list);
        std::cout << "{\"observation\":" << obscuro::quote(observation(board,board.turn)) << ",\"moves\":[";
        for(size_t i=0;i<list.size();i++) {
            if(i) std::cout << ',';
            std::cout << "{\"uci\":" << obscuro::quote(uci(list[i]))
                      << ",\"score\":" << scores[i]
                      << ",\"probability\":" << probabilities[i] << '}';
        }
        std::cout << "]}" << std::endl;
    }
}
