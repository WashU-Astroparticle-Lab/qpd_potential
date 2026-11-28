import json

import numpy as np
import pytest

from qpd_potential import fold, params, response as resp, response_matrix as rm


@pytest.mark.parametrize("design", params.DESIGNS.values(), ids=lambda d: d.name)
def test_zero_deposit_gives_signed_eq16_array_baseline(design):
    window = resp.DEFAULT_NOISE_WINDOW_S
    kt = design.K.value * window
    var = kt * design.n_0.value + (kt / design.v_tr.value)**2 * 16 * design.n_0.value * design.v_tr.value
    C = resp.calibrate_C(design)
    sigma = C * np.sqrt(params.N_SENSORS.value * var)
    samples, diag = rm.E_rec_samples(
        0., design, params.DEFAULT_CENSORING, C, np.random.default_rng(901), N_s=40000)
    assert diag["baseline_sigma_eV"] == pytest.approx(sigma)
    assert diag["fano_sigma_eV"] == 0.
    assert diag["P_zero_count"] == 1.
    assert abs(samples.mean()) < 0.025 * sigma
    assert samples.std() == pytest.approx(sigma, rel=0.015)
    assert resp.baseline_count_variance(design, window_s=0) == 0
    with pytest.raises(ValueError):
        resp.baseline_count_variance(design, window_s=-1)


@pytest.mark.parametrize("variant", params.CENSORING_VARIANTS)
def test_only_extra_fano_term_is_propagated_through_dead_time(variant):
    d = params.DESIGN_TA_AL
    gain = d.K.value * d.tau_qp.value / d.v_tr.value
    def linear_fano(qp):
        return d.fano.value * qp * gain**2
    assert resp.fano_count_variance(1., d, variant) == pytest.approx(linear_fano(1.), rel=1e-3)
    assert resp.fano_count_variance(1e7, d, variant) < 0.001 * linear_fano(1e7)


def test_linear_array_variance_matches_eq18_without_duplicate_shot_noise():
    d = params.DESIGN_AL_HF
    C = resp.calibrate_C(d)
    # Uniform sparse illumination makes the uncensored Poisson limit accurate.
    E = 1.
    qp = params.EPSILON.value * E / d.delta_tr.value
    gain = d.K.value * d.tau_qp.value / d.v_tr.value
    samples, diag = rm.E_rec_samples(
        E, d, params.DEFAULT_CENSORING, C, np.random.default_rng(1),
        f_prompt=0., noise_window_s=0., N_s=80000, M_pool=100)
    assert diag["fano_sigma_eV"]**2 == pytest.approx(C**2 * gain**2 * d.fano.value * qp, rel=1e-3)
    assert samples.var() == pytest.approx(C**2 * qp * (gain + gain**2 * d.fano.value), rel=0.02)
    assert samples.mean() == pytest.approx(E, abs=0.003)


def test_zero_deposit_underflow_conserves_signed_tail_and_signal_diagnostics():
    m = rm.build_matrix("Ta->Al", params.DEFAULT_CENSORING, np.array([0.]),
                        rm.build_E_rec_edges_eV(), N_s=6000)
    assert m["counts"].sum() == 6000
    assert 0.47 < m["R"][0, 0] < 0.53
    assert m["P_zero_count"][0] == 1.
    assert m["E_rec_p16_eV"][0] < 0 < m["E_rec_p84_eV"][0]

    # A bounded signed grid reports both lost tails with their true weights.
    bounded = rm.build_matrix("Ta->Al", params.DEFAULT_CENSORING, np.array([0.]),
                              np.array([-1., 0., 1.]), N_s=6000)
    lost = bounded["n_offgrid_low"][0] + bounded["n_offgrid_high"][0]
    assert 0 < lost < 6000
    assert bounded["R"].sum() == pytest.approx(1 - lost / 6000)


@pytest.mark.parametrize("design", params.DESIGNS)
def test_saved_count_noise_matrices(design):
    z = fold.load_design_extended(design, count_noise=True)
    meta = json.loads(str(z["meta_json"]))
    assert meta["noise_window_s"] == resp.DEFAULT_NOISE_WINDOW_S
    for variant in params.CENSORING_VARIANTS:
        counts = z[f"counts_{variant}"]
        assert counts.shape == (161, 744)
        assert np.all(counts.sum(axis=0) == meta["N_s"])
        assert np.allclose(z[f"R_{variant}"], counts / meta["N_s"])
        assert z[f"E_rec_p16_{variant}_eV"][0] < 0.
