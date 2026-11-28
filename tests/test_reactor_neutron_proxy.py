import numpy as np
import pytest

from qpd_potential import hfir, reactor_neutrons as rn


def test_group_areas_recover_conus_at_its_room_flux():
    edges, flux = rn.incident_spectrum(room_thermal=597 / 86400)
    centers = np.sqrt(edges[1:] * edges[:-1])
    group = np.searchsorted([0.4, 1e5], centers)
    np.testing.assert_allclose(np.bincount(group, weights=flux) * 86400,
                               [0.39e-3, 1.67e-3, 0.17e-3])
    assert np.all(np.diff(edges) > 0)
    assert np.all(rn.incident_spectrum(room_thermal=0)[1] == 0)
    assert np.all(flux[centers > 1e6] == 0)


def test_slowing_down_changes_only_the_intermediate_shape():
    edges, reference = rn.incident_spectrum()
    _, analytic = rn.incident_spectrum(slowing_down=True)
    mid = (edges[:-1] >= 0.4) & (edges[1:] <= 1e5)
    assert reference[mid].sum() == pytest.approx(analytic[mid].sum())
    density = analytic[mid] / np.log(edges[1:][mid] / edges[:-1][mid])
    np.testing.assert_allclose(density, density[0], rtol=1e-12)
    np.testing.assert_array_equal(analytic[~mid], reference[~mid])


@pytest.mark.parametrize("design,rate,analytic_rate", [("AlHf", 4.65, 5.45), ("TaAl", 5.00, 5.71)])
def test_exported_qpd_neutron_rates(design, rate, analytic_rate):
    path = hfir.ARTIFACT_DIR / f"reactor_neutron_reconstructed_{design}.csv"
    low, high, total, elastic, capture, analytic = np.loadtxt(path, delimiter=",", unpack=True)
    np.testing.assert_allclose(total, elastic + capture, rtol=1e-10)
    widths = np.clip(np.minimum(high, 100) - np.maximum(low, 10), 0, None)
    assert total @ widths / 1000 == pytest.approx(rate, abs=0.01)
    assert analytic @ widths / 1000 == pytest.approx(analytic_rate, abs=0.01)
