"""Generate PARMA primary energies or reduce analog ambient-neutron runs."""
import argparse
from pathlib import Path
import numpy as np

from qpd_potential import parma_neutron_flux as parma
from reduce import read_run

EDGES = np.array([0., 0.4, 1e5, 1e6, 1e7, np.inf])


def source():
    log_mev = np.linspace(np.log(1e-8), np.log(1e4), 2401)
    energy = np.exp(log_mev)
    per_log = energy * parma.differential_flux(energy).phi_cm2_s_mev
    cumulative = np.r_[0., np.cumsum((per_log[1:] + per_log[:-1]) * np.diff(log_mev) / 2)]
    return log_mev, cumulative


def sample(path, seed, n):
    if n < 2:
        raise ValueError("At least two histories required")
    log_mev, cumulative = source()
    u = np.random.default_rng(seed + 9000).random(n)
    ev = 1e6 * np.exp(np.interp(u * cumulative[-1], cumulative, log_mev))
    np.savetxt(path, ev, fmt="%.15g")


def summarize(paths, output):
    log_mev, cumulative = source()
    room = np.diff(np.interp(EDGES, 1e6 * np.exp(log_mev), cumulative))
    room = np.r_[room, cumulative[-1]]
    sums = np.zeros(len(room))
    squares = np.zeros_like(sums)
    count, seeds, geometry = 0, set(), None
    for path in paths:
        meta, hits = read_run(path)
        if meta["group"] != "3" or meta["splitting"] != "analog" or meta["seed"] in seeds:
            raise ValueError("Expected independent ambient runs")
        seeds.add(meta["seed"])
        signature = (meta["mode"], float(meta["source_radius_cm"]), float(meta["tally_radius_cm"]))
        if geometry is not None and geometry != signature:
            raise ValueError("Mixed geometries")
        geometry = signature
        n = int(meta["histories"])
        per_history = np.zeros((n, len(room)))
        if hits.size:
            event, energy, length = hits.T
            bins = np.searchsorted(EDGES, energy, side="right") - 1
            np.add.at(per_history, (event.astype(int), bins), length)
        per_history[:, -1] = per_history[:, :-1].sum(axis=1)
        sums += per_history.sum(axis=0)
        squares += np.square(per_history).sum(axis=0)
        count += n
    mode, radius, tally = geometry
    factor = room[-1] * 3 * radius**2 / (4 * tally**3)
    flux = factor * sums / count
    se = factor * np.sqrt(np.maximum(0., squares/count - (sums/count)**2) / (count-1))
    if mode == "bare" and abs(flux[-1] - room[-1]) > 5*se[-1]:
        raise ValueError("Vacuum normalization check failed")
    ratio = np.divide(room, flux, out=np.full_like(room, np.nan), where=flux>0)
    print(mode, count, "histories; total room, detector, MC SE, room/detector:",
          room[-1], flux[-1], se[-1], ratio[-1])
    np.savetxt(output, np.column_stack([np.r_[EDGES[:-1],0.], np.r_[EDGES[1:],np.inf],
                                        room, flux, se, ratio]), delimiter=",", fmt="%.10e",
               header=f"Geant4 {mode}, ambient PARMA outdoor spectrum 0.01 eV to 10 GeV. "
               f"{count} analog histories. Geant4 Shielding_HPT.\n"
               "Scalar flux; all neutron tracks, including secondaries and repeat visits. "
               "Each row compares room and detector at the same neutron energy. Last row is all energies.\n"
               "low_eV,high_eV,room_cm-2_s-1,detector_cm-2_s-1,detector_mc_se,room_over_detector")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("sample")
    gen.add_argument("path", type=Path)
    gen.add_argument("seed", type=int)
    gen.add_argument("histories", type=int)
    reduce = commands.add_parser("summarize")
    reduce.add_argument("output", type=Path)
    reduce.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "sample":
        sample(args.path, args.seed, args.histories)
    else:
        summarize(args.runs, args.output)
