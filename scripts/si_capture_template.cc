// Link against nrCascadeSim 0f7793e, src/{cascadeProd,isotope_info,lindhard,edepmath,weisskopf}.cpp.
#include "cascadeProd.h"
#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include <numeric>

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    int count = 0;
    bool valid = false;
    auto cascades = readCascadeDistributionFile(count, argv[1], valid);
    if (!valid || count != 14) return 2;
    std::mt19937 rng(72931);
    std::map<int, double> probability;
    for (auto& c : cascades) {
        constexpr int samples = 100000;
        auto events = siCascade(samples, c.cid, c.Sn, c.n, c.Elev, c.taus, c.A, &rng);
        for (const auto& event : events) {
            double deposit = std::accumulate(event.delE.begin(), event.delE.end(), 0.0);
            probability[static_cast<int>(std::floor(deposit))] += c.frac / samples;
        }
    }
    std::cout << "# Natural Si v3_natSi, nrCascadeSim, s2=0.1; absolute fraction per 1 eV bin.\n"
              << "# recoil_bin_center_eV,probability_per_capture\n" << std::setprecision(12);
    for (const auto& [bin, weight] : probability) std::cout << bin + 0.5 << ',' << weight << '\n';
}
