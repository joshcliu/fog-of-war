// Include the pinned native State and Hash definitions before compiling this probe.
#include <iostream>
#include <sys/resource.h>

// A dense index stores one uint32 per slot. The boards themselves live in one
// vector which the next turn can take ownership of without copying entries.
class BoardIndex {
public:
    explicit BoardIndex(size_t limit) {
        size_t size = 1;
        while (size < limit * 2) size *= 2;
        slots_.resize(size);
        boards.reserve(limit);
    }

    bool insert(const State& board) {
        const size_t mask = slots_.size()-1;
        size_t bucket = Hash{}(board) & mask;
        while (const uint32_t idx = slots_[bucket]) {
            if (boards[idx-1] == board) return false;
            bucket = (bucket+1) & mask;
        }
        boards.push_back(board);
        slots_[bucket] = static_cast<uint32_t>(boards.size());
        return true;
    }

    std::vector<State> boards;
private:
    std::vector<uint32_t> slots_;
};

int main() {
    // Synthetic distinct keys exercise footprint and indexing only. They do not
    // represent legal Fog of War positions or measure reply generation.
    constexpr uint32_t count = 16000000;
    std::vector<State> old(count);
    for (uint32_t i=0; i<count; ++i) {
        old[i].pieces[0] = i;
        old[i].colors[0] = uint64_t(i)*0x9e3779b97f4a7c15ULL;
    }
    const auto start = Clock::now();
    BoardIndex next(count);
    uint32_t duplicates = 0;
    for (const auto& parent : old) {
        auto child = parent;
        child.turn = !parent.turn;
        if (!next.insert(child)) return 2;
        if ((child.pieces[0] % 64)==0) {
            if (next.insert(child)) return 3;
            ++duplicates;
        }
    }
    if (next.boards.size()!=count || old.size()!=count) return 4;
    const auto duration=std::chrono::duration<double>(Clock::now()-start).count();
    struct rusage usage{};
    if (getrusage(RUSAGE_SELF,&usage)) return 5;
    old.swap(next.boards);
    if (old.back().turn || old.back().pieces[0]!=count-1) return 6;
    std::cout << "{\"parents\":" << count << ",\"children\":" << old.size()
              << ",\"bytesPerBoard\":" << sizeof(State) << ",\"duplicatesRejected\":" << duplicates
              << ",\"peakNativeMiB\":" << usage.ru_maxrss / 1024.0
              << ",\"indexSeconds\":" << duration << "}\n";
}
