#include "hidden_lines.hpp"
#include "frozen_policy.hpp"

int main() {
    try {
        initialize();
        auto book=hidden_lines::load_book(opponent_table);
        std::string color;
        size_t plies;
        std::cout<<std::setprecision(17);
        while(std::cin>>color>>plies) {
            if ((color!="white" && color!="black") || plies>5) throw std::runtime_error("bad query");
            bool side=color=="white";
            auto paths=hidden_lines::start(side);
            for(size_t i=0;i<plies;++i) {
                std::string move,view;
                if (!(std::cin>>move>>view)) throw std::runtime_error("incomplete query");
                paths=hidden_lines::advance(paths,side,move,view,book);
            }
            std::map<std::string,std::pair<double,double>> mass;
            for(const auto& path:paths) {
                auto fen=to_fen(path.board);
                auto& joint=mass[fen.substr(0,fen.find(' '))];
                joint.first+=path.prior; joint.second+=path.modeled;
            }
            std::cout<<mass.size()<<'\n';
            for(const auto& [board,p]:mass)
                std::cout<<board<<' '<<p.first<<' '<<p.second<<'\n';
            std::cout.flush();
        }
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n';return 1;
    }
}
