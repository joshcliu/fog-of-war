#pragma once
#include <fstream>
#include <stdexcept>
#include <string>
#include <unordered_map>

class OpeningForecast {
    std::unordered_map<std::string, std::string> entries;

    static std::string apply_patch(std::string view, const std::string& patch) {
        if (view.size() != 64 || patch.size() % 3) throw std::runtime_error("invalid observation patch");
        int previous = -1;
        for (size_t i = 0; i < patch.size(); i += 3) {
            const char a = patch[i], b = patch[i + 1], piece = patch[i + 2];
            if (a < '0' || a > '9' || b < '0' || b > '9') throw std::runtime_error("invalid square digits");
            const int square = (a - '0') * 10 + b - '0';
            if (square >= 64 || square <= previous || std::string("?rnbqkpRNBQKP-").find(piece) == std::string::npos)
                throw std::runtime_error("invalid forecast square");
            view[square] = piece;
            previous = square;
        }
        return view;
    }

public:
    void load(const char* path) {
        if (!path) throw std::runtime_error("missing opening forecast path");
        std::ifstream file(path);
        std::string row;
        while (std::getline(file, row)) {
            const auto tab = row.find('\t');
            if (tab == std::string::npos || !entries.emplace(row.substr(0, tab), row.substr(tab + 1)).second)
                throw std::runtime_error("invalid opening forecast table");
        }
        if (!file.eof() || entries.empty()) throw std::runtime_error("incomplete opening forecast table");
    }

    std::string predict(const std::string& history, bool white, size_t turn, const std::string& move,
                        const std::string& view, std::string& middle, std::string& next) const {
        auto row = entries.find("H|" + history + "/" + move + "/");
        if (row == entries.end()) {
            const std::string seat = white ? "white" : "black";
            row = entries.find("V|" + seat + "|" + std::to_string(turn) + "|" + move + "|" + view);
        }
        if (row == entries.end() || row->second == "!") return "!";
        const std::string& code = row->second;
        const auto split = code.find('/');
        if (split == std::string::npos) throw std::runtime_error("forecast missing second view");
        middle = apply_patch(view, code.substr(0, split));
        next = apply_patch(middle, code.substr(split + 1));
        return code;
    }
};
