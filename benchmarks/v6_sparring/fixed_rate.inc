        if (menu.size() != 3) return native;
        for (size_t a = 0; a < menu.size(); ++a) {
            features[a][0] = a == 0;
            features[a][1] = info.utilities[menu[a]] - info.utilities[first];
            for (size_t k = 2; k < width; ++k) features[a][k] /= samples;
        }
        size_t left = 1, right = 2;
        if (uci(info.actions[menu[right]]) < uci(info.actions[menu[left]])) std::swap(left, right);
        const auto& x = features[left];
        const auto& y = features[right];
        bool tactical_difference = false;
        for (size_t k = 2; k <= 5; ++k)
            tactical_difference |= std::abs(x[k] - y[k]) > .025;
        if (!tactical_difference) return native;

        const Features scale{1., 1., .15, .15, .15, .05, .4};
        Features contrast{};
        for (size_t k = 2; k < width; ++k)
            contrast[k] = std::clamp((x[k] - y[k]) / scale[k], -3., 3.);
        const double logit = 4. * (x[1] - y[1])
                             + std::inner_product(contrast.begin(), contrast.end(), weights.begin(), 0.);
        const double left_probability = 1. / (1. + std::exp(-logit));
        // Consume exactly two policy variates, independently of sampling worlds and of model weights.
        RNG choice_rng(seed ^ (uint64_t(agent.own_moves+1) * 0x9e3779b97f4a7c15ULL) ^ 0x3c6ef372fe94f82bULL);
        const double depart = std::generate_canonical<double,53>(choice_rng);
        const double choose_left = std::generate_canonical<double,53>(choice_rng);
        if (now() >= until) return native;
        size_t selected = 0;
        Vec gradient(width, 0.);
        double probability = .75;
        if (depart < .25) {
            selected = choose_left < left_probability ? left : right;
            probability = .25 * (selected == left ? left_probability : 1. - left_probability);
            for (size_t k = 2; k < width; ++k)
                gradient[k] = (int(selected == left) - left_probability) * contrast[k];
        }
        Metrics menu_data;
        for (size_t a = 0; a < menu.size(); ++a)
            menu_data.fields[uci(info.actions[menu[a]])] = array_json(Vec(features[a].begin(), features[a].end()));
        stats.fields["sparringFeatures"] = menu_data.json();
        stats.fields["sparringGradient"] = array_json(gradient);
        stats.set("sparringProbability", probability);
        stats.set("responseDepartDraw", depart);
        stats.set("responseAltDraw", choose_left);
        stats.set("responseLeftProbability", left_probability);
        stats.set("sparringSeconds", now() - start);
        return info.actions[menu[selected]];
