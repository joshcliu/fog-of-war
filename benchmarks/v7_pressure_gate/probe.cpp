#include "pressure.hpp"
#include <iostream>
#include <iomanip>
int main(int argc,char** argv){
    if(argc!=2) return 1;
    PressureForecast forecast(std::string(argv[1])=="white");
    int turn, n;
    size_t positions;
    while(std::cin>>turn>>positions>>n){
        std::vector<std::string> views(n);
        for(auto& view:views) if(!(std::cin>>view) || view.size()!=64) return 2;
        forecast.observe(views);
        std::cout<<std::setprecision(17)<<forecast.probability(views.back(),turn,positions)<<'\n';
    }
}
