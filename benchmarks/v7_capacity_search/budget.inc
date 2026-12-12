// Measure residency before allocating a second, contiguous copy at exact commit.
// Keep headroom for the sampler, Stockfish children, runtime and sampling conversion.
#include <cstdio>
#include <unistd.h>
static const bool wideCap = std::getenv("FOGITOS_WIDE_CAP") && std::string(std::getenv("FOGITOS_WIDE_CAP"))=="1";
static const bool bankedSearch = std::getenv("FOGITOS_BANKED_SEARCH") && std::string(std::getenv("FOGITOS_BANKED_SEARCH"))=="1";
static size_t pressureCaps = 0, distinctPeak = 0;
static bool memoryPressure(size_t distinct, size_t stateBytes) {
    FILE* file = std::fopen("/proc/self/statm","r");
    if (!file) return distinct >= 4000000;
    unsigned long totalPages=0, residentPages=0;
    const bool measured = std::fscanf(file,"%lu %lu",&totalPages,&residentPages)==2;
    std::fclose(file);
    const long pageBytes = sysconf(_SC_PAGESIZE);
    if (!measured || pageBytes<=0) return distinct >= 4000000;
    constexpr size_t MiB=1024*1024;
    return size_t(residentPages)*pageBytes + distinct*stateBytes + 192*MiB >= 2688*MiB;
}
