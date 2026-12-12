#include "belief.cpp"
#include "adaptive.hpp"
#include "exchange_search.hpp"

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    initialize();
    std::string fen;
    std::vector<State> roots;
    while (std::getline(std::cin,fen)) roots.push_back(from_fen(fen));
    const Move ordinary=parse_move(argv[1]);
    const auto timed=exchange_search::select(roots,ordinary,obscuro::now()-1);
    if (!timed.expired || uci(timed.move)!=argv[1]) return 3;
    const auto decision=exchange_search::select(roots,ordinary,obscuro::infinity);
    obscuro::Metrics report, policy;
    for (const auto& [sights,m]:decision.result.policy) policy.text(sights,uci(m));
    report.fields["policy"]=policy.json();
    report.fields["floors"]=obscuro::array_json(obscuro::Vec(decision.result.floors.begin(),decision.result.floors.end()));
    report.text("selected",uci(decision.move));
    report.set("completed",decision.completed);
    std::cout<<report.json()<<std::endl;
}
