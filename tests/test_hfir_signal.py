import numpy as np
import pytest

from flux.assemble_spectrum import assemble
from flux.normalization import MEV_TO_J
from qpd_potential import cevns, fold, hfir


def test_hfir_flux_uses_u235_fissions_at_proposed_position():
    spectrum = assemble()
    fissions_per_second = 85e6 / (202.4 * MEV_TO_J)
    expected = spectrum.per_isotope["235U"] * fissions_per_second / (4 * np.pi * 500**2)
    flux = cevns.ReactorFlux(hfir.FLUX_PATH)
    np.testing.assert_allclose(flux.E, spectrum.E, rtol=1e-10)
    np.testing.assert_allclose(flux.phi, expected, rtol=1e-10)


@pytest.mark.parametrize("design,expected", [("Al->Hf", 48.46), ("Ta->Al", 47.82)])
def test_hfir_triggered_roi_per_kg_live_day(design, expected):
    signal = fold.run_cevns_fold_extended(design, path=hfir.RECOIL_PATH, count_noise=True)
    edges = signal["E_rec_edges_eV"]
    widths = np.maximum(0, np.minimum(edges[1:], 100) - np.maximum(edges[:-1], 10))
    assert signal["N_rec_trigger"] @ (widths / np.diff(edges)) == pytest.approx(expected, abs=0.01)
