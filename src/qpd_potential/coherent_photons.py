"""Thin-target environmental gamma recoils in natural Ge and Si, per kg of target."""
from pathlib import Path

import numpy as np
from scipy.constants import Avogadro, physical_constants
from scipy.special import ndtr

from . import compton_source, params


_DATA = Path(__file__).resolve().parents[2] / "data" / "external"
_REFERENCE_EV = 1_461_000.0
_U_EV = physical_constants["atomic mass constant energy equivalent in MeV"][0] * 1e6
_MOLAR_MASS = {"Ge": params.GE_MOLAR_MASS.value, "Si": 28.085}
# Same harmonic-mean convention as the project's Ge impulse approximation.
# Si: NCrystal 4.4.6 Si_sg227.ncmat, integral(g)/integral(g/E), including
# a quadratic acoustic continuation from zero to the first VDOS point.
_PHONON_EV = {"Ge": params.OMEGA_BAR_eV.value, "Si": 0.02981299}


def deposit_density(material, dep_edges_eV, *, steps=2400):
    """Binned deposits [counts/kg/day/keV] before shielding or trigger.

    Use Robinson Fig. 1 and Eqs. 1–4 (leading order in photon/atom mass).
    Transfer the reference cross section at fixed momentum using Thomson's
    polarization factor and angular Jacobian. Above the reference momentum
    range, hold the reduced squared amplitude at its backscatter value.
    This extrapolation omits energy-dependent changes to the Delbrück amplitude.
    """
    molar_mass = _MOLAR_MASS[material]
    recoil, dsigma = np.loadtxt(_DATA / f"robinson_{material.lower()}_coherent_fig1.csv",
                                delimiter=",", unpack=True)
    lines = compton_source.load_gamma_lines()
    # Align the plotted endpoint (and its recoil axis) with the natural-target
    # mass. Preserve the reference cross-section integral in this change of axis.
    ref_max = 2 * _REFERENCE_EV**2 / (molar_mass * _U_EV)
    axis_scale = ref_max / recoil[-1]
    recoil *= axis_scale
    dsigma /= axis_scale
    ref_cos = 1 - 2 * recoil / ref_max
    reduced = dsigma / (1 + ref_cos**2)
    endpoints = np.array([ref_max * (line.energy_keV * 1000 / _REFERENCE_EV)**2
                          for line in lines])
    edges = np.unique(np.r_[np.geomspace(recoil[0], endpoints.max(), steps + 1),
                            recoil, endpoints])
    centers = np.sqrt(edges[:-1] * edges[1:])
    amplitude = np.exp(np.interp(np.log(centers), np.log(recoil), np.log(reduced)))
    rate = np.zeros_like(centers)
    for line, endpoint in zip(lines, endpoints):
        allowed = centers < endpoint
        cosine = 1 - 2 * centers[allowed] / endpoint
        rate[allowed] += line.flux_cm2_s * (ref_max / endpoint) * (1 + cosine**2) * amplitude[allowed]
    counts = rate * np.diff(edges) * (1000 * Avogadro / molar_mass) * 86400 * 1e-24
    # Integrate the recoil impulse kernel directly into the deposited-energy
    # bins, including migration across the lower edge without renormalization.
    sigma = np.sqrt(centers * _PHONON_EV[material])
    cdf = ndtr((np.asarray(dep_edges_eV)[None, :] - centers[:, None]) / sigma[:, None])
    return (counts @ np.diff(cdf, axis=1)) / (np.diff(dep_edges_eV) / 1000)
