"""Convert per-history track lengths into an absolute differential scalar flux."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from qpd_potential import reactor_neutrons as rn

# Full-power source hypothesis. Only the thermal normalization is from HFIR.
ROOM = rn.ROOM_THERMAL_CM2_S * np.array([1., rn.ROOM_INTERMEDIATE_CONUS / rn.ROOM_THERMAL_CONUS,
                                        7. / rn.ROOM_THERMAL_CONUS])
BANDS = np.array([0., 0.4, 1e5, np.inf])
EDGES = np.unique(np.r_[np.logspace(-6, 6, 49), 0.4])
PROVENANCE = ("HFIR room-field scenario. Geant4 11.3 Shielding_HPT, G4NDL 4.7.1.\n"
              "Closed 10000 lb shield: 20 cm water, 0.5 cm 30 wt% natural-B rubber, 10 cm Pb.\n"
              "Isotropic HFIR ON thermal survey proxy 1.26 cm^-2 s^-1. CONUS outside-shield group ratios.\n"
              "15 cm radius vacuum tally at detector position. All uncertainties are MC only.\n"
              "Zero-score bins are unresolved. No detector veto applied to flux.")


def incident_bins():
    from scipy.special import gammainc

    def thermal_cdf(energy):
        return gammainc(2., np.clip(energy, 0.001, 0.4) / 0.0253)
    cdf = thermal_cdf(EDGES)
    flux = ROOM[0] * np.diff(cdf) / (cdf[-1] - cdf[0])
    for room, low, high in zip(ROOM[1:], [0.4, 1e5], [1e5, 1e6]):
        flux += room * np.diff(np.log(np.clip(EDGES, low, high))) / np.log(high / low)
    return flux


def read_run(path):
    with path.open() as stream:
        meta = dict(pair.split("=") for pair in stream.readline().removeprefix("# ").split())
        stream.readline()
        lines = stream.readlines()
    if not lines or lines.pop().strip() != "# complete":
        raise ValueError(f"Incomplete transport run in {path}")
    hits = np.loadtxt(lines, delimiter=",", ndmin=2) if lines else np.empty((0, 3))
    return meta, hits


def tally(hits, edges):
    # Sum all visits and split descendants by source history BEFORE squaring.
    if hits.size == 0:
        return np.zeros((2, len(edges)-1))
    events, energy, lengths = hits.T
    hist = np.searchsorted(edges, energy, side="right") - 1
    if np.any((hist < 0) | (hist >= len(edges)-1)):
        raise ValueError("Transport tally outside the exported energy range")
    _, rows = np.unique(events, return_inverse=True)
    event_flux = np.zeros((rows.max()+1, len(edges)-1))
    np.add.at(event_flux, (rows, hist), lengths)
    return np.array([event_flux.sum(axis=0), np.square(event_flux).sum(axis=0)])


def reduce_runs(paths):
    # Fine spectral bins, three broad groups, and an independently tallied total.
    # The latter two retain inter-bin covariance within a history.
    edgesets = (EDGES, BANDS, np.array([0., np.inf]))
    moments = np.zeros((3, 2, sum(len(e)-1 for e in edgesets)))
    histories = np.zeros(3, dtype=int)
    seeds = set()
    config = None
    for path in paths:
        meta, hits = read_run(path)
        signature = (meta["mode"], float(meta["source_radius_cm"]), float(meta["tally_radius_cm"]))
        if config is not None and config != signature:
            raise ValueError("Incompatible geometries")
        config = signature
        if meta["seed"] in seeds:
            raise ValueError("Independent run seeds required")
        seeds.add(meta["seed"])
        group = int(meta["group"])
        histories[group] += int(meta["histories"])
        moments[group] += np.hstack([tally(hits, edges) for edges in edgesets])
    if np.any(histories < 2):
        raise ValueError("Each source group needs a completed run")
    mode, source_radius, tally_radius = config
    # Isotropic inward current = scalar flux / 4. Multiply by source area
    # and divide the summed chord length by the scoring volume.
    factor = np.pi * source_radius**2 / (4*np.pi*tally_radius**3/3)
    n = histories[:, None]
    mean = moments[:, 0] / n
    var_mean = np.maximum(0., moments[:, 1]/n - mean**2) / (n-1)
    components = ROOM[:, None] * factor * mean
    flux = components.sum(axis=0)
    se = factor * np.sqrt(ROOM**2 @ var_mean)
    print(mode, "source histories", histories)
    print("flux by incident group", ROOM * factor * mean[:, -1])
    print("flux by arrival group, then total", flux[-4:], "+/-", se[-4:])
    return mode, flux, se, components


def write_spectrum(out, paths):
    mode, flux, se, components = reduce_runs(paths)
    if mode == "bare":
        if np.any(np.abs(flux[-4:-1] - ROOM) > 5*se[-4:-1]):
            raise ValueError("Bare tally fails the incident group normalization check")
        return
    room = incident_bins()
    width = np.diff(EDGES)
    dlog = np.diff(np.log(EDGES))
    out.mkdir(exist_ok=True, parents=True)
    np.savetxt(out / "geant4_neutron_flux.csv",
               np.column_stack([EDGES[:-1], EDGES[1:], room, flux[:-4], se[:-4],
                                flux[:-4]/width, se[:-4]/width, flux[:-4]/dlog, *components[:, :-4]]),
               delimiter=",", fmt="%.10e", header=PROVENANCE + "\n"
               "E_low_eV,E_high_eV,room_bin_cm-2_s-1,detector_bin_cm-2_s-1,detector_bin_mc_se,"
               "detector_dPhi_dE_cm-2_s-1_eV-1,dPhi_dE_mc_se,detector_dPhi_dlnE_cm-2_s-1,"
               "from_thermal_bin_cm-2_s-1,from_intermediate_bin_cm-2_s-1,from_fast_bin_cm-2_s-1")
    np.savetxt(out / "geant4_neutron_groups.csv",
               np.column_stack([np.r_[BANDS[:-1], 0], np.r_[BANDS[1:], np.inf],
                                np.r_[ROOM, ROOM.sum()], flux[-4:], se[-4:], *components[:, -4:]]),
               delimiter=",", fmt="%.10e", header=PROVENANCE + "\nLast row is the total.\n"
               "E_low_eV,E_high_eV,room_cm-2_s-1,detector_cm-2_s-1,detector_mc_se,"
               "from_thermal_cm-2_s-1,from_intermediate_cm-2_s-1,from_fast_cm-2_s-1")
    fig, ax = plt.subplots(figsize=(8, 4.9), layout="constrained")
    ax.stairs(np.where(room > 0, room/dlog, np.nan), EDGES, baseline=None,
              color="#6a7785", label="Assumed HFIR room spectrum")
    center = np.sqrt(EDGES[1:] * EDGES[:-1])
    seen = flux[:-4] > 0
    ax.errorbar(center[seen], flux[:-4][seen]/dlog[seen],
                yerr=se[:-4][seen]/dlog[seen], xerr=(np.vstack([center-EDGES[:-1], EDGES[1:]-center]))[:, seen],
                fmt="o", ms=3, lw=1, color="#006b66", label="At detector position · MC ±1 SE")
    ax.set(xscale="log", yscale="log", xlim=(EDGES[:-1][seen].min(initial=1e-3), 1e6),
           xlabel="Neutron energy [eV]", ylabel=r"$d\Phi/d\ln E$ [neutrons cm$^{-2}$ s$^{-1}$]",
           title="HFIR closed-shield estimate · neutron flux before veto")
    ax.legend(frameon=False)
    ax.grid(alpha=0.2, which="major")
    fig.savefig(out / "geant4_neutron_flux.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, default=rn.hfir.ARTIFACT_DIR)
    args = parser.parse_args()
    write_spectrum(args.output, args.runs)
