"""HFIR reactor leakage proxy. Build with PYTHONPATH=src python -m qpd_potential.reactor_neutrons."""
import numpy as np

from . import capture_recoil, fold, hfir, neutron_recoil as nr

DATA = hfir.ARTIFACT_DIR.parents[1] / "data"
FLUX_PATH = hfir.ARTIFACT_DIR / "reactor_neutron_flux.csv"
RECOIL_PATH = hfir.ARTIFACT_DIR / "reactor_neutron_recoils.csv"
ROOM_RECOIL_PATH = hfir.ARTIFACT_DIR / "reactor_neutron_room_elastic_recoils.csv"
# HFIR Fig. 14 survey point, external thermal field (not ON minus OFF).
ROOM_THERMAL_CM2_S = 1.26
SECONDS_PER_DAY = 86400
# CONUS Tables 6 and 12. Group boundaries in eV, fluences in cm^-2 day^-1.
GROUP_EDGES = np.array([0.001, 0.4, 1e5, 19.6e6])
DIODE_GROUPS = np.array([0.39e-3, 1.67e-3, 0.17e-3])
ROOM_THERMAL_CONUS = 597
ROOM_INTERMEDIATE_CONUS = 142
NOTE = (
    "HFIR reactor-neutron proxy, normalized to an external thermal field of 1.26 cm^-2 s^-1.\n"
    "HFIR survey Fig. 14: https://arxiv.org/abs/1506.03547 . Survey flux assigned to reactor operation.\n"
    "Effective wafer scalar fluence assumes the CONUS room spectrum and shield transfer;\n"
    "shape from Fig. 24, integrated groups from Table 12: https://arxiv.org/abs/1903.09269 .\n"
    "The slowing_down columns use dPhi/dE proportional to 1/E in 0.4 eV to 100 keV at fixed group flux.\n"
    "No additional ambient-neutron attenuation or inverse-square scaling. Rates per reactor-on day."
)


def incident_spectrum(room_thermal=ROOM_THERMAL_CM2_S, *, slowing_down=False):
    """Return energy edges [eV] and bin-integrated at-wafer flux [cm^-2 s^-1]."""
    if not np.isfinite(room_thermal) or room_thermal < 0:
        raise ValueError("External thermal flux must be finite and nonnegative.")
    low, high, height = np.loadtxt(DATA / "conus_reactor_neutrons_fig24.csv",
                                   delimiter=",", unpack=True)
    edges = np.unique(np.r_[GROUP_EDGES, low, high])
    edges = edges[(edges >= GROUP_EDGES[0]) & (edges <= GROUP_EDGES[-1])]
    centers = np.sqrt(edges[:-1] * edges[1:])
    group = np.searchsorted(GROUP_EDGES[1:], centers)
    bin_height = height[np.searchsorted(high, centers)]
    if slowing_down:
        # Ideal moderation gives constant flux per unit ln(E) in the intermediate group.
        # Keep measured-room normalization and the reference thermal/fast shapes.
        bin_height[group == 1] = 1.0
    weights = bin_height * np.log(edges[1:] / edges[:-1])
    area = np.bincount(group, weights=weights)
    flux = weights / area[group] * DIODE_GROUPS[group] * room_thermal / ROOM_THERMAL_CONUS
    return edges, flux


def thermal_capture_rate(edges, bin_flux):
    """Captures/kg/day below 0.4 eV. Average Ge's 1/v cross section in each log bin."""
    table = hfir.ARTIFACT_DIR.parent / "v2.0" / "ge_capture_xs.csv"
    with table.open() as stream:
        data = (line for line in stream if not line.startswith(("#", "E_eV")))
        energy, xs = np.loadtxt(data, delimiter=",", usecols=(0, 6), unpack=True)
    ref_eV = 0.0253
    xs_ref = np.interp(ref_eV, energy, xs)
    use = edges[1:] <= GROUP_EDGES[1]
    lo, hi = edges[:-1][use], edges[1:][use]
    avg_xs = 2 * xs_ref * np.sqrt(ref_eV) * (1/np.sqrt(lo) - 1/np.sqrt(hi)) / np.log(hi/lo)
    return float(bin_flux[use] @ avg_xs * 1e-24 * nr.n_ge_per_kg() * SECONDS_PER_DAY)


def build_room_elastic_table():
    """Intermediate-energy reactor neutrons before any event-rate suppression."""
    low, high = GROUP_EDGES[1:3]
    room_flux = ROOM_THERMAL_CM2_S * ROOM_INTERMEDIATE_CONUS / ROOM_THERMAL_CONUS
    per_log = room_flux / np.log(high / low)

    def flux_per_mev(energy):
        return np.where((energy >= low) & (energy <= high), 1e6 * per_log / energy, 0)

    _, recoil = nr.native_recoil_axis()
    elastic = nr.fold_dRdT(recoil, flux_fn=flux_per_mev, per_decade=1600)
    hfir.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    np.savetxt(ROOM_RECOIL_PATH, np.column_stack((recoil, elastic)), delimiter=",", fmt="%.12e",
               header=f"External intermediate flux = {room_flux:.9g} neutrons/cm2/s.\n"
               "HFIR Fig. 14 thermal reading times CONUS Table 12 outside-shield ratio (142/597).\n"
               "dPhi/dE proportional to 1/E from 0.4 eV to 100 keV. Natural Ge elastic recoils only.\n"
               "Apply the ambient neutron event-rate divisor once in the spectrum plot.\n"
               "broadened_provenance = false\nT_eV,unshielded_elastic_per_kg_day_keV")


def build_tables():
    build_room_elastic_table()
    edges, bin_flux = incident_spectrum()
    per_log = bin_flux / np.log(edges[1:] / edges[:-1])
    _, slowing_flux = incident_spectrum(slowing_down=True)
    slowing_per_log = slowing_flux / np.log(edges[1:] / edges[:-1])
    hfir.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    np.savetxt(FLUX_PATH, np.column_stack((edges[:-1], edges[1:], bin_flux,
                                          bin_flux / np.diff(edges), per_log, slowing_flux, slowing_per_log)),
               delimiter=",", fmt="%.12e", header=NOTE + "\nE_low_eV,E_high_eV,"
               "bin_flux_n_cm-2_s-1,mean_dPhi_dE_per_eV,dPhi_dlnE_n_cm-2_s-1,"
               "slowing_down_bin_flux_n_cm-2_s-1,slowing_down_dPhi_dlnE_n_cm-2_s-1")

    def flux_per_mev(energy, heights):
        idx = np.searchsorted(edges, energy, side="right") - 1
        inside = (idx >= 0) & (idx < bin_flux.size)
        return np.where(inside, heights[np.clip(idx, 0, bin_flux.size-1)] * 1e6 / energy, 0)

    recoil_edges, recoil = nr.native_recoil_axis()
    elastic = nr.fold_dRdT(recoil, flux_fn=lambda e: flux_per_mev(e, per_log), per_decade=800)
    slowing_elastic = nr.fold_dRdT(recoil, flux_fn=lambda e: flux_per_mev(e, slowing_per_log),
                                   per_decade=800)
    captures = thermal_capture_rate(edges, bin_flux)
    cascade = capture_recoil.recoil_spectrum(recoil_edges / 1000, mode="lifetime",
                                             capture_rate_per_kg_day=captures)
    np.savetxt(RECOIL_PATH, np.column_stack((recoil, elastic + cascade.dRdT, elastic, cascade.dRdT,
                                             slowing_elastic + cascade.dRdT)),
               delimiter=",", fmt="%.12e", header=NOTE + "\nbroadened_provenance = false\n"
               f"Thermal captures {captures:.6g}/kg/day; resolved fraction {cascade.coverage_fraction:.5f}.\n"
               "Prompt thermal capture recoil assumes emitted photons escape. Thermal cascades only.\n"
               "T_eV,total_modeled_per_kg_day_keV,elastic_per_kg_day_keV,resolved_capture_per_kg_day_keV,"
               "slowing_down_total_per_kg_day_keV")
    for design, tag in (("Al->Hf", "AlHf"), ("Ta->Al", "TaAl")):
        components = [fold.run_neutron_fold_extended(design, path=RECOIL_PATH,
                      count_noise=True, rate_column=col) for col in (2, 3)]
        rec_edges = components[0]["E_rec_edges_eV"]
        rates = [s["dRdErec_trigger"] for s in components]
        slowing_rate = fold.run_neutron_fold_extended(design, path=RECOIL_PATH, count_noise=True,
                                                      rate_column=4)["dRdErec_trigger"]
        path = hfir.ARTIFACT_DIR / f"reactor_neutron_reconstructed_{tag}.csv"
        np.savetxt(path, np.column_stack((rec_edges[:-1], rec_edges[1:], sum(rates), *rates, slowing_rate)),
                   delimiter=",", fmt="%.12e", header=NOTE + "\n" + design +
                   " QPD trigger and count noise. First bin includes negative-estimate underflow.\n"
                   "E_low_eV,E_high_eV,total_modeled_per_kg_day_keV,elastic_per_kg_day_keV,"
                   "resolved_thermal_capture_per_kg_day_keV,slowing_down_total_per_kg_day_keV")
        widths = np.clip(np.minimum(rec_edges[1:], 100) - np.maximum(rec_edges[:-1], 10), 0, None)
        print(design, "10–100 eV counts/kg/day (elastic, resolved thermal capture):",
              [float(r @ widths / 1000) for r in rates])
        print(design, "slowing-down model, total:", float(slowing_rate @ widths / 1000))

    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2), layout="constrained")
    ax.stairs(per_log, edges, color="#175e72", baseline=None, label="CONUS spectral shape")
    ax.stairs(slowing_per_log, edges, color="#a14c16", linestyle="--", baseline=None,
              label="Slowing-down model")
    ax.legend(frameon=False)
    ax.set(xscale="log", xlim=(edges[0], 1e6), ylim=(0, None),
           xlabel="Incident neutron energy [eV]",
           ylabel=r"$d\Phi/d\ln E_n$ [neutrons cm$^{-2}$ s$^{-1}$]",
           title="Reactor neutrons at the Ge wafer\nHFIR survey normalization · CONUS shield proxy")
    ax.grid(which="major", alpha=0.22)
    fig.savefig(hfir.ARTIFACT_DIR / "reactor_neutron_flux.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    build_tables()
