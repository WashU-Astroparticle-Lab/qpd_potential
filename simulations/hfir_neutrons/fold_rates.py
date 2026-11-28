"""Fold passive-shield scalar flux into Ge events, then apply the two veto scenarios."""
import csv

import numpy as np

from qpd_potential import capture_recoil, fold, neutron_recoil as nr, reactor_neutrons as rn


def build_rates(folder=rn.hfir.ARTIFACT_DIR):
    lo, hi, flux = np.loadtxt(folder / "geant4_neutron_flux.csv", delimiter=",",
                              usecols=(0, 1, 3), unpack=True)
    per_ln = flux / np.log(hi / lo)

    def flux_per_mev(energy):
        index = np.searchsorted(hi, energy, side="right")
        return np.where((energy >= lo[0]) & (index < flux.size),
                        1e6 * per_ln[np.minimum(index, flux.size-1)] / energy, 0.)

    edges, recoil = nr.native_recoil_axis()
    elastic = nr.fold_dRdT(recoil, flux_fn=flux_per_mev, per_decade=1600)
    captures = rn.thermal_capture_rate(np.r_[lo, hi[-1]], flux)
    cascade = capture_recoil.recoil_spectrum(edges/1000, mode="lifetime",
                                             capture_rate_per_kg_day=captures)
    path = folder / "geant4_neutron_recoils.csv"
    np.savetxt(path, np.column_stack([recoil, elastic + cascade.dRdT, elastic, cascade.dRdT]),
               delimiter=",", fmt="%.12e",
               header="Geant4 passive-shield flux. Ge elastic plus resolved thermal-capture recoils.\n"
               f"Thermal captures/kg/day = {captures:.8g}, cascade coverage = {cascade.coverage_fraction:.5g}.\n"
               "Pre-veto. Capture photons assumed to escape.\nbroadened_provenance = false\n"
               "T_eV,total_per_kg_day_keV,elastic_per_kg_day_keV,resolved_capture_per_kg_day_keV")

    with ((folder / "geant4_neutron_veto_rates.csv").open("w", newline="") as stream,
          (folder / "geant4_neutron_reconstructed.csv").open("w", newline="") as spectra):
        writer = csv.writer(stream)
        spectrum = csv.writer(spectra)
        spectrum.writerow(["design", "E_rec_low_eV", "E_rec_high_eV", "pre_veto_per_kg_day_keV",
                           "veto200_per_kg_day_keV", "veto1000_per_kg_day_keV"])
        writer.writerow(["design", "E_rec_lo_eV", "E_rec_hi_eV", "veto_divisor",
                         "elastic_per_kg_day", "resolved_capture_per_kg_day", "total_per_kg_day"])
        for design in ("Al->Hf", "Ta->Al"):
            components = [fold.run_neutron_fold_extended(design, path=path, rate_column=k,
                                                         count_noise=True) for k in (2, 3)]
            e = components[0]["E_rec_edges_eV"]
            widths = np.clip(np.minimum(e[1:], 100) - np.maximum(e[:-1], 10), 0, None) / 1000
            densities = np.array([c["dRdErec_trigger"] for c in components])
            total = densities.sum(axis=0)
            spectrum.writerows((design, a, b, y, y/200, y/1000)
                               for a, b, y in zip(e[:-1], e[1:], total))
            rates = densities @ widths
            for divisor in (1, 200, 1000):
                writer.writerow([design, 10, 100, divisor, *(rates / divisor), rates.sum() / divisor])


if __name__ == "__main__":
    build_rates()
