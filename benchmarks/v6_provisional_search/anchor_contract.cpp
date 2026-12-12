// Compare the ordinary helper and immutable parent handoff using the same private packets.
#include "preview.hpp"
#include <future>
#include <iostream>

using namespace preview;

static uint64_t board_digest(const std::vector<State>& boards) {
    uint64_t sum = 1469598103934665603ULL;
    for (const auto& board : boards) sum = (sum ^ Hash{}(board)) * 1099511628211ULL;
    return sum;
}

static void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

#ifdef SHARE_ANCHOR
using Checkpoint = std::shared_ptr<const std::vector<State>>;

static Checkpoint retain(Pool& pool) {
    require(!pool.states.empty(), "empty source checkpoint");
    return std::make_shared<const std::vector<State>>(std::move(pool.states));
}

static int apply_actual(Pool& primary, const Checkpoint& source, const std::string& actual) {
    int failed = fb_move_from(primary, *source, actual.c_str());
    // On failure the ordinary worker exposes the last complete endpoint for recovery.
    if (failed) primary.states = *source;
    return failed;
}
#endif

int main(int argc, char** argv) {
    try {
        require(argc == 4, "expected side, turn and engine");
        initialize();
        ::setenv("FOW_BOOKMARK", "1", 1);
        bool side = std::string(argv[1]) == "white";
        size_t turn = std::stoul(argv[2]);
        Pool primary(side, 4000000);
        Shadow helper(side, 193726, argv[3]);
        size_t count;
        require(static_cast<bool>(std::cin >> count), "missing history size");
        std::string event;
        for (size_t index = 0; index < count; ++index) {
            require(static_cast<bool>(std::cin >> event), "short history");
            if (event.substr(0, 2) == "a:") move_pool(primary, event.substr(2));
            else if (event.substr(0, 2) == "o:") observe_pool(primary, event.substr(2));
            else throw std::runtime_error("invalid private event");
            helper.remember(event);
        }
        Packet next{};
        next.turn = turn;
        next.bank = 25;
        std::string first, second;
        require(static_cast<bool>(std::cin >> next.previous >> first >> second), "missing turn");
        require(first.size() == 64 && second.size() == 64, "bad observations");
        next.views = {first, second};
        uint64_t original = board_digest(primary.states);
        size_t boards = primary.states.size();
        auto flags = std::make_pair(primary.started, primary.pending);

#ifdef SHARE_ANCHOR
        auto address = primary.states.data();
        auto pinned = retain(primary);
        require(pinned->data() == address, "activation copied the parent vector");
        require(apply_actual(primary, pinned, "a1a1") != 0, "invalid move accepted");
        require(board_digest(primary.states) == original &&
                std::make_pair(primary.started, primary.pending) == flags, "rollback changed belief");
        // Discard the copy made for the injected failure, keeping the original immutable handle.
        std::vector<State>{}.swap(primary.states);
        std::weak_ptr<const std::vector<State>> lifetime = pinned;
        auto task = std::async(std::launch::async, [&helper, flags, checkpoint=pinned] {
            helper.anchor(flags.first, flags.second, checkpoint);
        });
        require(!apply_actual(primary, pinned, next.previous), "primary move failed");
        pinned.reset();
#else
        require(fb_move(&primary, "a1a1") != 0, "invalid move accepted");
        require(board_digest(primary.states) == original &&
                std::make_pair(primary.started, primary.pending) == flags, "rollback changed belief");
        helper.anchor(primary);
        move_pool(primary, next.previous);
#endif
        observe_pool(primary, first);
        observe_pool(primary, second);
#ifdef SHARE_ANCHOR
        task.get();
        auto retained = lifetime.lock();
        require(retained && helper.refill().anchor_data() == address, "helper lost original allocation");
        require(board_digest(*retained) == original, "primary mutated retained boards");
#endif
        auto& refill = helper.refill();
        refill.append(next);
        // Fixed completion, no time-dependent choice or engine evaluation in this contract.
        auto recovered = refill.catch_up(INFINITY);
        for (const auto& board : recovered) {
            require(std::find(primary.states.begin(), primary.states.end(), board) != primary.states.end(),
                    "refill published a board outside the completed primary endpoint");
        }
        std::cout << "{\"parents\":" << boards << ",\"checkpointDigest\":\"" << original
                  << "\",\"stateBytes\":" << sizeof(State) << ",\"sample\":" << helper.sample().size()
                  << ",\"sampleDigest\":\"" << board_digest(helper.sample()) << "\",\"refillParentsVisited\":"
                  << refill.visited() << ",\"refillResults\":" << recovered.size() << ",\"refillDigest\":\""
                  << board_digest(recovered) << "\",\"primaryPositions\":" << primary.states.size()
                  << ",\"primaryDigest\":\"" << board_digest(primary.states) << "\",\"started\":"
                  << int(primary.started) << ",\"pending\":" << int(primary.pending) << "}" << std::endl;
    } catch (const std::exception& error) {
        std::cerr << error.what() << std::endl;
        return 1;
    }
}
