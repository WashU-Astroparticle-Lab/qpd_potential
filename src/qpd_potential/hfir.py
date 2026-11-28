"""Operating-site CEvNS inputs. Rebuild with PYTHONPATH=src python -m qpd_potential.hfir."""
from pathlib import Path

import numpy as np

from flux.assemble_spectrum import SEAM_LO, assemble
from flux.build_flux_table import rel_uncertainty
from flux.normalization import absolute_flux
from . import cevns, cevns_subev


POWER_MW = 85.0
BASELINE_M = 5.0
SITE_LABEL = f"Oak Ridge HFIR · {POWER_MW:g} MW thermal at {BASELINE_M:g} m (assumed)"
ARTIFACT_DIR = Path(__file__).resolve().parents[2] / "artifacts" / "hfir"
FLUX_PATH = ARTIFACT_DIR / "reactor_flux.csv"
RECOIL_PATH = ARTIFACT_DIR / "cevns_dRdT.csv"
PROVENANCE = (
    f"# {SITE_LABEL}. Point core. Rates per full-power live day.\n"
    "# MINER proposed position: https://arxiv.org/pdf/2510.15999 (p. 10).\n"
    "# Pure U-235 fission approximation, 202.4 MeV thermal/fission. Fission only.\n"
    "# Low-energy continuation and fractional flux band use the project model.\n"
)


def build_tables():
    """Write the HFIR flux and natural-Ge recoil spectrum for the detector fold."""
    spectrum = assemble(fractions={"235U": 1.0})
    flux = absolute_flux(spectrum.fission_weighted(), spectrum.fractions,
                         p_th_w=POWER_MW * 1e6, d_cm=BASELINE_M * 100)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    above = spectrum.E >= SEAM_LO
    columns = np.column_stack((spectrum.E, flux, np.where(above, flux, 0.0),
                               np.where(above, 0.0, flux), np.zeros_like(flux),
                               rel_uncertainty(spectrum.E)))
    np.savetxt(FLUX_PATH, columns, delimiter=",", fmt="%.12e", comments="",
               header=PROVENANCE + "E_nu_MeV,flux_nu_per_cm2_per_s_per_MeV,"
               "flux_fission_HM,flux_fission_summation,flux_ncapture_238U,rel_uncertainty")
    cevns_subev.write_ext_dRdT_table(str(RECOIL_PATH),
                                     flux=cevns.ReactorFlux(str(FLUX_PATH)),
                                     normalization_header=PROVENANCE)


if __name__ == "__main__":
    build_tables()
