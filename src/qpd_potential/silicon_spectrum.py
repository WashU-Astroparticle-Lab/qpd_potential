"""Natural-Si deposit rates for the HFIR projection; all densities per kg Si/day/keV."""
from functools import lru_cache

import numpy as np
from scipy.constants import Avogadro

from . import (cevns, coherent_photons, compton_deposit, compton_source, hfir,
               ia_broadening, neutron_recoil, params)

DATA = hfir.ARTIFACT_DIR.parents[1] / "data" / "external"
ABUNDANCE = {28: .92223, 29: .04685, 30: .03092}
ATOMS_PER_KG = 1000 * Avogadro / 28.085
DAY = 86400.
OMEGA_EV = coherent_photons._PHONON_EV["Si"]
SURFACE_EXPOSURE_DAYS = 8.0


def activation(production, half_life_days, exposure_days=SURFACE_EXPOSURE_DAYS):
    """Start-of-run Si activity for an initially clean wafer with zero cooldown."""
    return production * -np.expm1(-np.log(2) * exposure_days / half_life_days)


def ec_lines():
    """(energy in eV, decays/kg/day) for contained atomic and daughter recoil energy.

    Escaping nuclear gamma, stopped-daughter approximation for excited branches;
    the Be excited branch uses its centroid (no intrinsic Doppler lineshape).
    """
    be = activation(9.4, 53.22)
    na = activation(49.6, 2.6018 * 365.25)
    be_lines = []
    for shell_energy, weight in [(51.2, 1/1.07), (0., .07/1.07)]:
        for recoil, branch in [(56.83, .8956), (11.3 + 17.5, .1044)]:
            be_lines.append((shell_energy + recoil, be * weight * branch))
    # Dominant 1274.5 keV excited branch of 22Ne. ENSDF subshell EC coefficients.
    recoil = ((2843.20 - 1274.53)**2 + 1274.53**2) / (2 * 22 * 931.494)
    na_lines = [(binding + recoil, na * .99944 * fraction) for binding, fraction in
                [(870.2, .0927), (48.5, .007674), (0., .0001076)]]
    return [(r"$^{7}$Be", be_lines), (r"$^{22}$Na", na_lines)]


def compton_density(edges_eV):
    """Thin-wafer single Compton scattering, Klein–Nishina × the Si Hubbell function."""
    x, sf = np.loadtxt(DATA / "si_incoherent_sf.csv", delimiter=",", unpack=True)
    def scattering(q):
        return np.where(q < x[0], sf[0] * (q/x[0])**2,
                        np.exp(np.interp(np.log(np.maximum(q, 1e-300)), np.log(x), np.log(sf))))
    edges = edges_eV / 1000
    counts = np.zeros(len(edges)-1)
    nodes, weights = np.polynomial.legendre.leggauss(6)
    for line in compton_source.load_gamma_lines():
        limits = np.minimum(edges, compton_source.compton_edge_kev(line.energy_keV))
        half = np.diff(limits) / 2
        t = limits[:-1, None] + half[:, None] * (1 + nodes)
        xs = compton_deposit.dsigma_dT_incoh(line.energy_keV, t, scattering_function=scattering)
        counts += line.flux_cm2_s * half * (xs @ weights)
    return counts * ATOMS_PER_KG * DAY / np.diff(edges)


@lru_cache(maxsize=1)
def _cevns_grid():
    flux = cevns.ReactorFlux(str(hfir.FLUX_PATH))
    tmax = 1000 * cevns.T_max_keV(flux.E_max, 28 * 931.494)
    t = np.geomspace(.01, tmax, 360)
    y = np.zeros_like(t)
    for a, fraction in ABUNDANCE.items():
        iso = params.GeIsotope(a, 14, a - 14, fraction, a * 931.494, f"{a}Si")
        y += [cevns._fold_isotope(v/1000, iso, flux, True, atoms_per_kg=ATOMS_PER_KG) for v in t]
    return t, y


def recoil_densities(edges):
    """Si signal and neutron channels; same incident fields and 20 MeV elastic ceiling as Ge."""
    centers = np.sqrt(edges[1:] * edges[:-1])
    widths = np.diff(edges) / 1000
    t, y = _cevns_grid()
    counts = {"cevns": widths * np.interp(centers, t, y, right=0),
              "ambient": np.zeros_like(centers), "elastic": np.zeros_like(centers)}
    lo, hi, at_wafer = np.loadtxt(hfir.ARTIFACT_DIR / "geant4_neutron_flux.csv",
                                  delimiter=",", usecols=(0,1,3), unpack=True)
    flux_file = hfir.ARTIFACT_DIR.parent / "v2.0" / "neutron_flux_continuity.csv"
    with flux_file.open() as stream:
        rows = (l for l in stream if not l.startswith(("#", "region,")))
        incident, ambient = np.loadtxt(rows, delimiter=",", usecols=(1, 2), unpack=True)
    order = np.argsort(incident)
    with np.load(DATA / "si_elastic_xs.npz") as tables:
        for a, fraction in ABUNDANCE.items():
            xs_e, xs = tables[str(a)].T
            nodes = np.unique(np.r_[xs_e, lo, hi, 5., np.geomspace(.01, 2e7, 12001)])
            nodes = nodes[(nodes >= .01) & (nodes <= 2e7)]
            en = np.sqrt(nodes[1:] * nodes[:-1])
            sigma = np.interp(en, xs_e, xs)
            bound = en < 5
            sigma[bound] = np.interp(en[bound], *tables["bound"].T)
            # Equal flux per log energy within each transported arrival bin.
            idx = np.searchsorted(hi, en).clip(max=len(hi)-1)
            reactor = np.where((en >= lo[0]) & (en < hi[-1]),
                               at_wafer[idx] * np.log(nodes[1:]/nodes[:-1]) / np.log(hi[idx]/lo[idx]), 0)
            surface = np.exp(np.interp(np.log(en), np.log(incident[order]), np.log(ambient[order])))
            surface *= np.diff(nodes) / 1e6  # PARMA density per MeV
            cap = neutron_recoil.kinematic_factor(a) * en
            # Uniform recoil density up to the two-body endpoint for isotropic CM scattering.
            for key, fluence in (("ambient", surface), ("elastic", reactor)):
                rate = DAY * ATOMS_PER_KG * fraction * 1e-24 * sigma * fluence
                tail = np.r_[np.cumsum(rate[::-1])[::-1], 0.]
                slope = np.r_[np.cumsum((rate/cap)[::-1])[::-1], 0.]
                ix = np.searchsorted(cap, edges)
                survival = tail[ix] - edges * slope[ix]
                counts[key] += np.maximum(-np.diff(survival), 0)
    th = np.minimum(hi, .4)
    use = lo < th
    # NIST natural-Si absorption at 2200 m/s; integrate 1/v in log-flat arrival bins.
    sigma_weight = 2 * .171 * np.sqrt(.0253) * (lo[use]**-.5 - th[use]**-.5) / np.log(hi[use]/lo[use])
    capture_rate = DAY * ATOMS_PER_KG * 1e-24 * (at_wafer[use] @ sigma_weight)
    energy, prob = np.loadtxt(DATA / "nrcascadesim/si_capture_template.csv", delimiter=",", unpack=True)
    counts["capture"] = capture_rate * np.histogram(energy, bins=edges, weights=prob)[0]
    return {key: ia_broadening.broaden_counts(edges, n, omega_bar_eV=OMEGA_EV)[0] / widths
            for key, n in counts.items()}
