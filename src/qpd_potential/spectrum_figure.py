"""The notebook's shielded single-design spectrum with QPD count-noise resolution."""
from dataclasses import dataclass

from matplotlib.colors import LinearSegmentedColormap
import matplotlib.pyplot as plt
import numpy as np

from . import coherent_photons, compton_deposit, cosmogenic_intrinsic, fold, muon_analytic, params
from . import hfir, reactor_neutrons, response, response_matrix, silicon_spectrum, trigger

SCENARIO_TRIGGER_SHARPNESS = 8
GOAL_E50_EV = 0.5
SCENARIO_E50_EV = {"Goal": GOAL_E50_EV, "Plan": 5.0, "Baseline": 12.0}
COSMOGENIC_NEUTRON_DIVISOR = {"Goal": 1000, "Plan": 200, "Baseline": 100}
SCENARIO_ROI_BOUNDS = {
    ("Ge", "Goal"): (0.5, 700), ("Si", "Goal"): (5, 1000),
    ("Ge", "Plan"): (10, 300), ("Si", "Plan"): (35, 500),
    ("Ge", "Baseline"): (20, 100), ("Si", "Baseline"): (100, 200),
}


@dataclass(frozen=True)
class EnergyROI:
    low_eV: float
    high_eV: float
    signal: float
    background: float

    @property
    def signal_to_background(self):
        """Ratio of integrated CEvNS counts to all modeled background counts."""
        if self.background == 0:
            return np.inf if self.signal > 0 else np.nan
        return self.signal / self.background


def _best_roi(rec_edges, signal, background, ec_histograms, xlim, threshold_eV,
              roi_bounds=(None, None)):
    """Maximize integrated S/B with specified endpoints fixed, breaking ties by signal yield."""
    # The first reconstruction bin also holds negative estimates.
    low = max(xlim[0], rec_edges[1], threshold_eV)
    high = min(xlim[1], rec_edges[-1])
    if low >= high:
        raise ValueError("The plotted range must extend above the reconstructed-energy threshold.")
    fixed_low, fixed_high = roi_bounds
    if fixed_low is not None:
        if not low <= fixed_low < high:
            raise ValueError("The fixed lower ROI edge must be in the eligible energy range.")
        low = fixed_low
    if fixed_high is not None:
        if not low < fixed_high <= high:
            raise ValueError("The fixed upper ROI edge must exceed the lower edge and be visible.")
        high = fixed_high
    edges = np.unique(np.concatenate(([low, high], rec_edges, *(e for e, _ in ec_histograms))))
    edges = edges[(edges >= low) & (edges <= high)]

    widths = np.diff(edges)
    def rebin(bin_edges, counts):
        # The combined grid contains every histogram boundary inside the scan.
        index = np.searchsorted(bin_edges, edges[:-1], side="right") - 1
        inside = (index >= 0) & (index < len(counts))
        result = np.zeros_like(widths)
        j = index[inside]
        result[inside] = counts[j] * (widths[inside] / np.diff(bin_edges)[j])
        return result

    s = rebin(rec_edges[1:], signal[1:])
    b = rebin(rec_edges[1:], background[1:])
    for line_edges, line_counts in ec_histograms:
        b += rebin(line_edges, line_counts)
    best = EnergyROI(low, high, s.sum(), b.sum())
    if fixed_low is not None and fixed_high is not None:
        return best
    starts = range(edges.size - 1) if fixed_low is None else (0,)
    for i in starts:
        first_end = i + 1 if fixed_high is None else edges.size - 1
        offset = first_end - i - 1
        sw, bw = np.cumsum(s[i:])[offset:], np.cumsum(b[i:])[offset:]
        scores = np.divide(sw, bw, out=np.full_like(sw, -np.inf), where=bw > 0)
        scores[(bw == 0) & (sw > 0)] = np.inf
        if np.all(scores == -np.inf):
            continue
        # Counts are nonnegative, so the last tied endpoint retains the most signal.
        j = np.flatnonzero(np.isclose(scores, scores.max(), rtol=1e-12, atol=0))[-1]
        tied = np.isclose(scores[j], best.signal_to_background, rtol=1e-12, atol=0)
        if (sw[j] > best.signal if tied else scores[j] > best.signal_to_background):
            best = EnergyROI(edges[i], edges[first_end + j], sw[j], bw[j])
    return best


# The anchor energy is on the reconstructed curve. Offsets are in display points.
_STYLES = {
    "CEvNS": ("#bd2432", 45, (6, 12)),
    "Cosmogenic neutrons": ("#203b70", 18, (-5, -17)),
    "Reactor n elastic": ("#2578b2", 2.8, (-8, 13)),
    "Reactor n capture": ("#158893", 210, (-4, -15)),
    "Coherent γ": ("#287045", 2.4, (-4, 11)),
    "Compton γ": ("#767016", 12500, (-9, 12)),
    "Cosmic muons": ("#404047", 31500, (-4, 12)),
    "³H β": ("#965526", 6, (4, 9)),
}
_EC_COLORS = ("#6643a2", "#a34e89")
_SI_LABEL_POSITIONS = {
    "CEvNS": (25, (5, 14)),
    "Coherent γ": (1.1, (-4, 8)),
    "Reactor n capture": (430, (5, -23)),
}


def _label_curve(ax, label, color, x, y, anchor, offset):
    xmin, xmax = ax.get_xlim()
    ymin, ymax = ax.get_ylim()
    visible = (x >= xmin) & (x <= xmax) & (y >= ymin) & (y <= ymax)
    if not np.any(visible):
        return False
    x, y = x[visible], y[visible]
    i = np.argmin(np.abs(np.log(x / anchor)))
    ax.annotate(label, xy=(x[i], y[i]), xytext=offset, textcoords="offset points",
                ha="left" if offset[0] >= 0 else "right", va="center",
                fontsize=7.3, color=color, weight="semibold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.13", fc="white", ec="none", alpha=0.86),
                arrowprops=dict(arrowstyle="-", color=color, lw=0.85,
                                shrinkA=1, shrinkB=0))
    return True


def plot_single_design_spectrum(design, suppression, xlim, ylim, show_deposited=True,
                                *, reactor_neutron_scale=1.0, slowing_down=None, material="Ge",
                                scenario=None, trigger_sharpness=SCENARIO_TRIGGER_SHARPNESS,
                                e50_eV=None, return_roi=False, roi_bounds=None):
    """Plot the scenario's specified reconstructed-energy ROI, or use explicit bounds."""
    if material not in ("Ge", "Si"):
        raise ValueError("material must be Ge or Si")
    if not np.isfinite(reactor_neutron_scale) or reactor_neutron_scale < 0:
        raise ValueError("Reactor neutron scale must be finite and nonnegative.")
    if scenario is None:
        scenario = "Goal" if suppression.get("neutron", 200) == 1000 else ""
    if scenario == "12 eV":
        scenario = "Baseline"
    if roi_bounds is None:
        roi_bounds = SCENARIO_ROI_BOUNDS.get((material, scenario), (None, None))
    if e50_eV is None:
        e50_eV = SCENARIO_E50_EV.get(scenario, params.TRIGGER_E50.value)
    elastic_divisor = suppression.get("reactor_elastic", 10 if scenario in SCENARIO_E50_EV else 1)
    if not np.isfinite(elastic_divisor) or elastic_divisor <= 0:
        raise ValueError("Reactor elastic suppression must be positive and finite.")
    trigger_args = dict(e50_eV=e50_eV, sharpness=trigger_sharpness)
    matrix = fold.load_design_extended(design, count_noise=True)
    dep_edges = matrix["E_dep_edges_eV"]
    rec_edges = matrix["E_rec_edges_eV"]
    rec_centers = matrix["E_rec_centers_eV"]
    dep_centers = matrix["E_dep_centers_eV"]
    efficiency = trigger.P_trig(dep_centers, **trigger_args)
    variant = params.DEFAULT_CENSORING
    kernel = matrix[f"R_{variant}"]
    rec_width_keV = np.diff(rec_edges) / 1000
    roi_width_keV = np.maximum(0, np.minimum(rec_edges[1:], 100) -
                               np.maximum(rec_edges[:-1], 10)) / 1000

    fig, ax = plt.subplots(figsize=(6.9, 4.15), layout="constrained")
    ylim = (max(1e-2, ylim[0]), ylim[1])
    ax.set(xscale="log", yscale="log", xlim=xlim, ylim=ylim,
           xlabel="Energy [eV]" if show_deposited else "Reconstructed energy [eV]",
           ylabel=rf"$dR/dE$ [counts kg$_{{\mathrm{{{material}}}}}^{{-1}}$ day$^{{-1}}$ keV$^{{-1}}$]")
    shade = LinearSegmentedColormap.from_list("saturation", ["#ffffff", "#b9b9b9"])
    ax.pcolormesh(np.geomspace(100, 1e5, 257), ylim, np.linspace(0, 1, 256)[None, :],
                  cmap=shade, shading="flat", zorder=-5, rasterized=True)
    ax.tick_params(labelsize=8)
    ax.grid(True, which="major", color="#707880", alpha=0.18)
    ax.set_axisbelow(True)

    def plot_continuum(deposited_eV, deposited_density, rec_counts, factor, label, width):
        style = _STYLES.get(label, _STYLES["Reactor n elastic"])
        color, anchor, offset = style
        if material == "Si":
            anchor, offset = _SI_LABEL_POSITIONS.get(label, (anchor, offset))
        if scenario == "Baseline" and material == "Ge" and label == "³H β":
            anchor, offset = 16, (-12, 13)
        density = rec_counts / (rec_width_keV * factor)
        # The first matrix bin includes all negative estimates and has no log-axis density.
        ax.plot(rec_centers[1:], np.ma.masked_less_equal(density[1:], 0), color=color,
                lw=width, label=label, zorder=4 if label == "CEvNS" else 3)
        if show_deposited:
            ax.plot(deposited_eV, np.ma.masked_less_equal(deposited_density / factor, 0),
                    color=color, lw=1, ls=":", alpha=0.65)
        labeled = _label_curve(ax, label, color, rec_centers[1:], density[1:], anchor, offset)
        if show_deposited and not labeled:
            _label_curve(ax, f"{label} (dep.)", color, deposited_eV,
                         deposited_density / factor, anchor, offset)
        return rec_counts / factor

    def detected_counts(deposited_density):
        counts = deposited_density * (np.diff(dep_edges) / 1000)
        return kernel @ (counts * efficiency)

    gamma_factor = suppression["compton"]
    gamma_deposit = coherent_photons.deposit_density(material, dep_edges)
    gamma_counts = detected_counts(gamma_deposit)
    factor = suppression.get("neutron", COSMOGENIC_NEUTRON_DIVISOR.get(scenario, 200))
    if material == "Si":
        if slowing_down is not None:
            raise ValueError("The legacy diode neutron proxy is specific to Ge.")
        densities = silicon_spectrum.recoil_densities(dep_edges)
        def silicon_curve(key):
            density = densities[key]
            return dep_centers, density, detected_counts(density)
        signal_curve = silicon_curve("cevns")
        ambient_curve = silicon_curve("ambient")
        reactor_curves = [(silicon_curve(k), label) for k, label in (
            ("elastic", "Reactor n elastic"),
            ("capture", "Reactor n capture"))] if reactor_neutron_scale else []
        compton = silicon_spectrum.compton_density(dep_edges)
        tritium = cosmogenic_intrinsic.tritium_deposit(
            dep_edges / 1000, silicon_spectrum.activation(124., 4499.9))
        lines = silicon_spectrum.ec_lines()
    else:
        cevns = fold.run_cevns_fold_extended(design, path=hfir.RECOIL_PATH, count_noise=True,
                                             **trigger_args)
        neutron = fold.run_neutron_fold_extended(design, count_noise=True, **trigger_args)
        recoil = fold.read_cevns(cevns["cevns_table"])
        signal_curve = recoil["T_eV"], recoil["dRdT_total"], cevns["N_rec_trigger"]
        recoil = fold.read_neutron_recoil_table(fold.NEUTRON_EXT_CSV)
        ambient_curve = recoil["T_eV"], recoil["dRdT"], neutron["N_rec_trigger"]
        reactor_curves = []
        if reactor_neutron_scale:
            path = hfir.ARTIFACT_DIR / "geant4_neutron_recoils.csv"
            components = [(2, "Reactor n elastic"),
                          (3, "Reactor n capture")]
            if slowing_down is not None:
                path = reactor_neutrons.RECOIL_PATH
                label = "Reactor neutrons (slowing-down)" if slowing_down else "Reactor neutrons (proxy)"
                components = [(4 if slowing_down else 1, label)]
            for column, label in components:
                reactor = fold.run_neutron_fold_extended(design, path=path, rate_column=column,
                                                         count_noise=True, **trigger_args)
                reactor_curves.append(((dep_centers, reactor["dRdEdep"], reactor["N_rec_trigger"]),
                                       label))
        compton = compton_deposit.run_compton_analytic("v2.0-ext").dRdE
        tritium = cosmogenic_intrinsic.tritium_deposit(dep_edges / 1000)
        lines = []
        for isotope, label in (("68Ge", r"$^{68}$Ge"), ("65Zn", r"$^{65}$Zn")):
            rates = cosmogenic_intrinsic.ec_line_rates(isotope)
            energies = cosmogenic_intrinsic.ec_line_energies_eV(isotope)
            lines.append((label, [(e, rates[shell]) for shell, e in energies.items()]))

    signal = plot_continuum(*signal_curve, suppression.get("cevns", 1), "CEvNS", 2.3)
    background = plot_continuum(*ambient_curve, factor, "Cosmogenic neutrons", 1)
    for (e, d, n), label in reactor_curves:
        background += plot_continuum(e, d * reactor_neutron_scale, n * reactor_neutron_scale,
                                     elastic_divisor if label != "Reactor n capture" else 1, label, 1.5)
    background += plot_continuum(dep_centers, gamma_deposit, gamma_counts, gamma_factor,
                                 "Coherent γ", 1.6)
    muon = muon_analytic.run_muon_analytic("v2.0-ext", material=material).dRdE
    for density, factor, label in (
        (compton, gamma_factor, "Compton γ"),
        (muon, suppression.get("muon", 1000), "Cosmic muons"),
    ):
        background += plot_continuum(dep_centers, density, detected_counts(density), factor, label, 1.3)
    background += plot_continuum(tritium.centers_keV * 1000, tritium.dRdE,
                                 detected_counts(tritium.dRdE), 1, "³H β", 1.3)

    # Sample exact shell energies. A single coarse log bin can be much wider than
    # the detector resolution. Use the same samples for the plot and ROI counts.
    calibration = response.calibrate_C(design, variant)
    ec_histograms = []
    ec_10_100 = 0.0
    for (label, energy_rates), color in zip(lines, _EC_COLORS):
        peaks = []
        for energy, activity in energy_rates:
            seed = response_matrix.column_seed_sequence(20261127, design, variant, energy)
            samples, _ = response_matrix.E_rec_samples(
                energy, design, variant, calibration, np.random.default_rng(seed),
                count_noise=True, N_s=60000)
            rate = activity * trigger.P_trig(energy, **trigger_args)
            ec_10_100 += rate * np.mean((samples >= 10) & (samples < 100))
            counts, edges = np.histogram(samples, bins=60)
            line_counts = rate * counts / samples.size
            ec_histograms.append((edges, line_counts))
            density = line_counts / (np.diff(edges) / 1000)
            ax.stairs(density, edges, color=color, lw=1.3)
            peak = np.argmax(density)
            peaks.append(((edges[peak] + edges[peak + 1]) / 2, density[peak]))
        x, y = np.asarray(peaks).T
        # In Ge the two K peaks are adjacent, so identify zinc by its L peak.
        anchor = 750 if label == r"$^{65}$Zn" else x[np.argmax(y)]
        _label_curve(ax, f"{label} EC", color, x, y, anchor, (6, 8))

    if show_deposited:
        ax.set_xlabel("Energy [eV]   ·   Solid = reconstructed, dotted = deposited", fontsize=9)
    roi = _best_roi(rec_edges, signal, background, ec_histograms, xlim, e50_eV, roi_bounds)
    ax.axvspan(roi.low_eV, roi.high_eV, color="#ca3546", alpha=0.10, lw=0, zorder=-3)
    title = ", ".join(filter(None, (material, scenario, "Oak Ridge HFIR")))
    ax.set_title(f"{title}   ·   S/B = {roi.signal_to_background:.2f}", fontsize=11)
    if return_roi:
        return fig, roi
    fraction = roi_width_keV / rec_width_keV
    return fig, (signal @ fraction) / (background @ fraction + ec_10_100)
