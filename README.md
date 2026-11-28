# qpd_potential
Physics potential of QPD-based detector

## Oak Ridge operating site

The current projection uses the 85 MW thermal High Flux Isotope Reactor at Oak Ridge, with MINER’s proposed 5 m position as the nominal QPD baseline. The Ge and Si figures in the notebook’s final section use this spectrum. Earlier paper-reproduction sections use their original reactor inputs. [Site assumptions and rates](GPD/PROJECT.md#operating-site--oak-ridge-hfir)

To regenerate the flux and natural-Ge recoil tables in `artifacts/hfir/`, run `PYTHONPATH=src python -m qpd_potential.hfir` in the `straxion` environment. Rerun the Ge figures after changing these inputs.

The [HFIR passive-shield estimate](simulations/hfir_neutrons/README.md) gives the [Geant4 neutron flux at the detector position](artifacts/hfir/geant4_neutron_flux.csv) and the [10–100 eV event rates (use the divisor-1 rows)](artifacts/hfir/geant4_neutron_veto_rates.csv).

The Ge and Si deployment spectra show reactor-neutron elastic scattering and resolved thermal-capture recoils separately. Both use the Geant4 post-shield flux under the assumed HFIR room field. The Geant4 calculation accounts for passive shielding. Each scenario assumes a further 10× shielding reduction for the reactor elastic rate and uses the full transported capture rate. Cosmogenic neutron shielding is 1000× in Goal and 200× in Plan. `REACTOR_NEUTRON_SCALE` scales the assumed reactor field uniformly. [Recoil components](artifacts/hfir/geant4_neutron_recoils.csv) · [Transport assumptions and reproduction commands](simulations/hfir_neutrons/README.md)

The notebook produces separate [Ge Goal](artifacts/v2.0/ge_goal_spectrum.png) and [Si Goal](artifacts/v2.0/si_goal_spectrum.png) figures with directly labeled curves and matching channel colors. Plan has separate Ge and Si figures with the same channels. The trigger reaches 50% at 0.5 eV deposited in Goal and 5 eV in Plan, with k = 8 for both. [Ge Plan](artifacts/v2.0/ge_plan_spectrum.png) · [Si Plan](artifacts/v2.0/si_plan_spectrum.png) Each red band marks the selected reconstructed-energy interval. Goal uses 0.5–700 eV in Ge and 5–1000 eV in Si. Plan uses 10–300 eV in Ge and 35–500 eV in Si. Each title reports CEvNS counts divided by the sum of all background counts in the red band. The spectrum exports are 300 dpi at 6.9 × 4.15 inches. Both targets use 500-fold gamma suppression. Si uses its own scattering, capture, stopping and cosmogenic inputs, with the Ge readout assumed at equal deposited energy. [Si inputs and approximations](docs/silicon_spectrum.md)

Baseline has a 12 eV threshold and uses 100× cosmogenic neutron suppression and k = 8. Its fixed reconstructed-energy windows are 20–100 eV for Ge and 100–200 eV for Si. It shares the Plan reactor-neutron, gamma and muon assumptions. [Ge spectrum](artifacts/v2.0/ge_baseline_spectrum.png) · [Si spectrum](artifacts/v2.0/si_baseline_spectrum.png)

## Energy resolution for a single deposit

Section 5 of `notebooks/paper_calculations.ipynb` includes an editable deposit energy.
The simulation reports the mean, standard deviation, and central 68% interval in eV
for both trap designs. The samples are signed, pedestal-subtracted energies before
trigger selection.

The model uses Eqs. 16–18 of Ramanathan et al., *Quantum parity detectors*.
For an effective count window `t_w`, each sensor contributes baseline count variance
`n_0 K t_w (1 + 16 K t_w / V_tr)`. The default 4 ms gives the two background means
in Table III using the project's parameters. A known pedestal and independent sensors
are assumed, so the variances add over all 10,300 sensors in the energy estimator.
The model treats this baseline as additive even during saturated pulses.

For each sensor, quasiparticle production adds variance `F N_qp`. We propagate it
through the local slope of the mean **registered** count, including dead time.
In the linear regime this gives the second term in Eq. 18. The existing tunneling
simulation supplies the first term. We use a Gaussian approximation for the two
additional array fluctuations. Set `noise_window_s` to study a different effective
window. The trigger efficiency is specified independently on deposited energy.

New calls to `response_matrix.E_rec_samples` and `build_matrix` include this
resolution by default. The standard logarithmic matrix stores negative estimates in
the underflow bin and computes its summary statistics from the signed samples.
The extended noise-inclusive matrices in `artifacts/count_noise/` can be rebuilt
with `PYTHONPATH=src python -m qpd_potential.response_matrix` in the `straxion`
environment. Pass `count_noise=True` to `fold.run_cevns_fold_extended`,
`run_neutron_fold_extended`, or `run_em_fold_extended` to use them for spectra.
The archived paper plots and the default paper-reproduction folds use their original
response matrices.

The editable single-design spectra at the end of the notebook use count noise
for all reconstructed channels. The full spectrum includes the electron-capture
lines sampled at each shell's deposited energy.
