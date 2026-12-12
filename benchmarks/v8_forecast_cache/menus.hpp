#pragma once
#include <ctime>
// Board-only products. History interning, repetition, values and CFR remain live.
struct PreparedMenu {
    std::vector<Move> moves;
    std::vector<State> children;
    std::vector<std::array<std::string, 2>> views;
};
inline PreparedMenu make_menu(const State& board, double deadline) {
    check_time(deadline);
    PreparedMenu menu;
    menu.moves=actions(board);
    for (auto move:menu.moves) {
        check_time(deadline);
        auto child=::apply(board,move);
        menu.children.push_back(child);
        menu.views.push_back({observation(child,false),observation(child,true)});
    }
    check_time(deadline);
    return menu;
}
using MenuBank=std::unordered_map<State,PreparedMenu,Hash>;
