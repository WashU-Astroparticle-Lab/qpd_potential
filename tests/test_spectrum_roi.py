import numpy as np
import pytest

from qpd_potential.spectrum_figure import _best_roi


def test_roi_resolves_ec_line_inside_a_continuum_bin():
    # Flat signal and continuum background from 1 to 11 eV. A narrow, intense
    # EC line splits the visible interval inside the same reconstruction bin.
    rec_edges = np.array([0., 1., 11.])
    signal = np.array([1000., 10.])
    background = np.array([0., 5.])
    line = (np.array([3., 3.1]), np.array([100.]))
    roi = _best_roi(rec_edges, signal, background, [line], (0.2, 9.), threshold_eV=2.)
    assert (roi.low_eV, roi.high_eV) == (3.1, 9.)
    assert roi.signal == pytest.approx(5.9)
    assert roi.background == pytest.approx(2.95)
    assert roi.signal_to_background == pytest.approx(5.9 / 2.95)


def test_roi_prefers_higher_ratio_even_with_fewer_counts():
    roi = _best_roi(np.arange(4.), np.array([0., 1., 100.]),
                    np.array([0., 0.1, 50.]), [], (1., 3.), 1.)
    assert (roi.low_eV, roi.high_eV) == (1., 2.)
    assert roi.signal_to_background == pytest.approx(10.)


def test_roi_starts_at_threshold_within_a_bin():
    roi = _best_roi(np.array([0., 0.1, 1., 2.]), np.array([0., 90., 0.]),
                    np.array([0., 9., 100.]), [], (0.1, 2.), threshold_eV=0.5)
    assert (roi.low_eV, roi.high_eV) == (0.5, 1.)
    assert roi.signal == pytest.approx(50.)
    assert roi.background == pytest.approx(5.)


@pytest.mark.parametrize("bounds,expected", [
    ((1.5, None), (1.5, 3., 10., 51.)),
    ((None, 3.5), (2., 3.5, 10., 51.)),
    ((1.5, 3.5), (1.5, 3.5, 10., 101.)),
])
def test_fixed_edges_include_partial_bins_and_optimize_only_free_edges(bounds, expected):
    roi = _best_roi(np.arange(5.), np.array([0., 0., 10., 0.]),
                    np.array([0., 100., 1., 100.]), [], (1., 4.), 1., bounds)
    assert (roi.low_eV, roi.high_eV, roi.signal, roi.background) == pytest.approx(expected)
