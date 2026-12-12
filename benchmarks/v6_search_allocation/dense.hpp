// Fixed-shape inference for the optional private search-allocation model.
#pragma once
#include <array>
#include <cmath>
#include <istream>
#include <stdexcept>

namespace obscuro::allocation_policy {
template<size_t Inputs, size_t Outputs>
struct Layer {
    std::array<std::array<double, Inputs>, Outputs> weights{};
    std::array<double, Outputs> biases{};

    void read(std::istream& in) {
        auto read_number = [&](double& number) {
            if (!(in >> number) || !std::isfinite(number))
                throw std::runtime_error("Invalid allocation MLP coefficient");
        };
        for (auto& row : weights)
            for (auto& number : row) read_number(number);
        for (auto& bias : biases) read_number(bias);
    }
    std::array<double, Outputs> forward(const std::array<double, Inputs>& x, bool relu) const {
        auto y = biases;
        for (size_t i = 0; i < Outputs; ++i) {
            for (size_t j = 0; j < Inputs; ++j) y[i] += weights[i][j] * x[j];
            if (relu && y[i] < 0.) y[i] = 0.;
        }
        return y;
    }
};

struct DenseScorer {
    Layer<16, 32> first;
    Layer<32, 32> second;
    Layer<32, 1> result;

    void read(std::istream& in) {
        first.read(in);
        second.read(in);
        result.read(in);
    }
    double score(const std::array<double, 16>& x) const {
        return result.forward(second.forward(first.forward(x, true), true), false)[0];
    }
};
}
