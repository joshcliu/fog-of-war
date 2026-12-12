#pragma once

#include <atomic>
#include <cstdint>
#include <limits>
#include <stdexcept>

namespace provisional {

// Place one instance in shared memory per game. Only the supervisor arms it.
// A generation belongs to exactly one private turn and consumed transcript.
class EarlySendPhase {
    enum class Phase : std::uint64_t { armed, updating, ready, claimed };
    std::atomic<std::uint64_t> state{0};
    static_assert(std::atomic<std::uint64_t>::is_always_lock_free,
                  "This experiment needs process-shared hardware atomics");

    static std::uint64_t tag(std::uint64_t generation, Phase phase) {
        if (generation == 0 || generation > std::numeric_limits<std::uint64_t>::max() / 4)
            throw std::invalid_argument("invalid turn generation");
        return generation * 4 + static_cast<std::uint64_t>(phase);
    }

    bool advance(std::uint64_t generation, Phase before, Phase after) {
        auto expected = tag(generation, before);
        return state.compare_exchange_strong(expected, tag(generation, after));
    }

public:
    // The sole writer of new generations calls this before sending the private packet.
    void arm(std::uint64_t generation) {
        auto initial = tag(generation, Phase::armed);
        if (generation <= state.load() / 4)
            throw std::invalid_argument("turn generations must increase");
        state.store(initial);
    }
    bool begin_update(std::uint64_t generation) {
        return advance(generation, Phase::armed, Phase::updating);
    }
    bool finish_update(std::uint64_t generation) {
        return advance(generation, Phase::updating, Phase::ready);
    }
    // Called only with a timely, legal helper policy for this exact transcript.
    bool claim_early_send(std::uint64_t generation) {
        return advance(generation, Phase::updating, Phase::claimed);
    }
};

}  // namespace provisional
