"""Passive-shield reduction of the project's ambient Ge elastic 10–100 eV event rate."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ambient import read_run, source
from qpd_potential import fold, neutron_recoil as nr


def roi(path, design):
    result = fold.run_neutron_fold_extended(design, path=path, count_noise=True)
    edges = result["E_rec_edges_eV"]
    widths = np.clip(np.minimum(edges[1:], 100.) - np.maximum(edges[:-1], 10.), 0., None)
    return result["dRdErec_trigger"] @ widths / 1000.


def calculate(paths, output, per_decade=8):
    # The same 20 MeV Ge elastic cross-section ceiling applies on both sides.
    _, cumulative = source()
    edges = np.geomspace(1e-4, nr.endf_ceiling_eV(),
                         1 + int(np.ceil(per_decade*np.log10(nr.endf_ceiling_eV()/1e-4))))
    bin_flux = np.zeros(len(edges)-1)
    n = 0
    seeds = set()
    for path in paths:
        meta, hits = read_run(path)
        if (meta["group"], meta["mode"], meta["splitting"]) != ("3", "shield", "analog") or meta["seed"] in seeds:
            raise ValueError("Independent shielded ambient runs required")
        seeds.add(meta["seed"])
        geometry = 3 * float(meta["source_radius_cm"])**2 / (4 * float(meta["tally_radius_cm"])**3)
        n += int(meta["histories"])
        bin_flux += geometry * np.histogram(hits[:,1], bins=edges, weights=hits[:,2])[0]
    per_ln = cumulative[-1] * bin_flux / (n * np.diff(np.log(edges)))

    def phi_per_mev(e):
        i = np.searchsorted(edges, e, side="right")-1
        return np.where((i>=0) & (i<len(per_ln)), 1e6*per_ln[np.clip(i,0,len(per_ln)-1)]/e, 0.)

    _, t = nr.native_recoil_axis()
    rate = nr.fold_dRdT(t, flux_fn=phi_per_mev, per_decade=1600)
    with TemporaryDirectory() as work, output.open("w", newline="") as stream:
        recoil = Path(work) / "recoil.csv"
        np.savetxt(recoil, np.column_stack([t, rate]), delimiter=",",
                   header="broadened_provenance = false\nT_eV,elastic_per_kg_day_keV")
        writer = csv.writer(stream)
        writer.writerow(["design","E_rec_low_eV","E_rec_high_eV","bare_per_kg_day",
                         "shield_per_kg_day","bare_over_shield"])
        for design in ("Al->Hf","Ta->Al"):
            bare = roi(fold.NEUTRON_EXT_CSV, design)
            shield = roi(recoil, design)
            writer.writerow([design, 10, 100, bare, shield, bare/shield])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    calculate(args.runs, args.output)
