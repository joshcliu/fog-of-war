"""Apply the optional mask kernel to an isolated copy of the frozen native source."""
import hashlib
from pathlib import Path
import shutil


def install(native):
    path = native / "belief.cpp"
    if hashlib.sha256(path.read_bytes()).hexdigest() != "c2058c638c1efaf77da70110ffde928d7cce682ba8312fd0f195d11692c544a3":
        raise ValueError("Unexpected RC13 belief source")
    text = path.read_text()
    start = "U visible(const State& s,bool side) {"
    end = "std::string observation(const State& s,bool side) {"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError("Unexpected visibility entry points")
    text = text.replace(start, "U enumerated_visible(const State& s,bool side) {")
    wrapper = """#include "vision.hpp"
U visible(const State& s,bool side) {
#if FOW_BULK_VISION
    return bulk_visible(s,side);
#else
    return enumerated_visible(s,side);
#endif
}
"""
    shutil.copyfile(Path(__file__).with_name("vision.hpp"), native / "vision.hpp")
    path.write_text(text.replace(end, wrapper + end))
