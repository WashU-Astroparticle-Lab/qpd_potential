# HFIR reactor-neutron estimate

This is a room-to-detector calculation for the proposed Oak Ridge deployment. The outputs are the [incident energy spectrum](../../artifacts/hfir/geant4_neutron_flux.csv), [group integrals](../../artifacts/hfir/geant4_neutron_groups.csv), [spectrum figure](../../artifacts/hfir/geant4_neutron_flux.png), and [veto scenarios in reconstructed energy](../../artifacts/hfir/geant4_neutron_veto_rates.csv).

## Result for this geometry

Across 1.39 million source histories, the total pre-veto scalar flux is **(1.050 ± 0.045) × 10⁻⁵ neutrons cm⁻² s⁻¹**. The uncertainty is one Monte Carlo standard error. The modeled room flux is 1.5745 neutrons cm⁻² s⁻¹. The 100 keV–1 MeV source group accounts for 89.5% of the transmitted flux, including neutrons that slow down before arrival.

| Energy on arrival | Detector-position flux (neutrons cm⁻² s⁻¹) |
| --- | ---: |
| Below 0.4 eV | (1.28 ± 0.20) × 10⁻⁶ |
| 0.4 eV–100 keV | (6.39 ± 0.30) × 10⁻⁶ |
| Above 100 keV | (2.83 ± 0.22) × 10⁻⁶ |

The combined spectra use the full post-shield reactor-neutron rates in 10–100 eV reconstructed energy, 11.16 counts/kg per full-power day for Al→Hf and 11.81 for Ta→Al. The 200× and 1000× shielding factors apply only to the independently modeled ambient neutron background.

With vacuum in all shield layers, the three measured group normalizations agreed with their inputs within 1.3 standard errors. As a spatial check, the same vacuum chords tallied within a concentric radius of 7.2 cm gave (0.980 ± 0.061) × 10⁻⁵ neutrons cm⁻² s⁻¹. This is 7% below the 15 cm tally, with a paired difference of 1.7 standard errors.

## Room field at full power

The boundary condition is an isotropic scalar neutron flux on the outside of the local shield. The 1.26 ± 0.04 neutrons cm⁻² s⁻¹ thermal reading comes from one PROSPECT survey point 15 cm above the HFIR floor at 85 MW. Other points in the same figure span 0.48–2.5. This calculation assigns the full 1.26 to reactor operation. Its reactor-correlated fraction, the spectrum at the planned detector height, and the angular distribution are unknown. The proposed 5 m antineutrino baseline does not set this boundary condition. [HFIR survey, Fig. 14 and §4.4](https://arxiv.org/pdf/1506.03547#page=14)

| Incident energy | Scalar flux (neutrons cm⁻² s⁻¹) | Assumed distribution within group |
| --- | ---: | --- |
| 0.001–0.4 eV | 1.26 | Thermal flux density proportional to E exp(−E/kT), kT = 0.0253 eV |
| 0.4 eV–100 keV | 0.29970 | Equal flux per unit ln E |
| 100 keV–1 MeV | 0.01477 | Equal flux per unit ln E |

The intermediate and fast amplitudes use the CONUS **outside-shield** ratios 142/597 and 7/597. CONUS reports 7 ± 5 cm⁻² day⁻¹ across its fast group up to 19.6 MeV and attributes its measured component above 1 MeV to reactor-independent backgrounds. Concentrating the fast group below 1 MeV is an explicit shape assumption for this case. An HFIR-specific harder component would require a new source run. Each output bin includes its contributions from the three source groups, so their normalizations can be varied separately. [CONUS, §5.3 and Table 12](https://arxiv.org/pdf/1903.09269#page=24)

The priority for the next estimate is a matched reactor-on/off measurement at the planned detector position, especially above 100 keV. This launch band represents 0.94% of the assumed incident flux. To update group amplitudes, multiply each launch-group contribution in the flux CSV by the ratio of new to original incident group flux, sum across launch groups in each arrival bin, and repeat the detector fold. Changing a within-group spectrum, extending the source above 1 MeV, or changing the shield layout calls for new transport.

## Local shield and scoring

The supplied inventory specifies lead bricks, 30% borated rubber, water bricks and approximately 10,000 lb total. For an example with definite areal densities, the calculation uses MINER's published TRIGA detector-shield thicknesses. The geometry consists of closed concentric spherical layers with an empty cavity of radius 44.12 cm. The mass fixes the cavity size after choosing the thicknesses. The outside diameter is 149.25 cm. [MINER detector shield, Fig. 1(c)](https://arxiv.org/pdf/2510.15999#page=3)

| Outside to inside | Thickness | Assumed material | Mass |
| --- | ---: | --- | ---: |
| Water bricks | 20 cm | Bulk liquid water | 1,058 kg |
| Borated rubber | 0.5 cm | 30 wt% natural elemental boron in polyisoprene, bulk density 1.30 g/cm³ | 24 kg |
| Lead bricks | 10 cm | Natural Pb, 11.35 g/cm³ | 3,454 kg |

Brick containers, seams, penetrations, room return after escape and cryostat internals are omitted. An opening that exposes the detector to the room could dominate the residual flux. The material certificate would establish whether 30% refers to elemental B or to a boron compound. These geometry and source uncertainties are outside the Monte Carlo error bars.

Geant4 11.3.0 transports neutrons with Shielding_HPT and G4NDL 4.7.1, including bound-hydrogen thermal scattering for liquid water. The rubber matrix uses the free-atom treatment. Only neutrons are tracked. The calculation excludes cosmic rays, capture-gamma backgrounds, veto interactions, and photoneutrons. The Ge wafer samples the modeled field as a small test detector. The flux tally averages an empty sphere of radius 15 cm around its position. It does not include self-shielding by the wafer.

For isotropic incidence, the inward source rate on the sphere is πR²Φ. Incident directions have p(cos θ) = 2 cos θ. Spherical symmetry permits a fixed launch point and azimuth. For each arrival-energy bin, the scorer multiplies the sum of weighted neutron path lengths per primary by the inward source rate and divides by the tally volume. The scorer counts return visits, splits tracks at inward boundaries to sample rare transmissions, and combines descendants and revisits from each primary before estimating sampling variance. The group and total errors use their own per-history sums, retaining correlations between energy bins. A bin with no scored histories is unresolved.

## Detector fold and archived veto scenarios

The fold uses the project’s natural-Ge elastic scattering model and resolved thermal-capture cascades with escaping photons. It then applies the trigger and the count-noise response for each QPD design. The [reconstructed spectra](../../artifacts/hfir/geant4_neutron_reconstructed.csv) give counts/kg/day/keV before veto and after each veto scenario. The first response bin includes negative-estimate underflow. The rate table integrates 10–100 eV **reconstructed** and divides by 1, 200 or 1000. Use the divisor-1 rows and the pre-veto spectrum column for the Geant4 shield scenario. The divided values record an earlier hypothetical additional veto. The flux table always reports the physical neutron field before veto. Unresolved cascade branches, epithermal capture and energy deposits from secondary gammas are outside the quoted event rates.

## Reproduction

From the repository root, source the environment for Geant4 and its data, then build with CMake. Run the Python analysis in the `straxion` environment with the project's NCrystal and ENDF reader available. The sparse raw files can be written to a temporary directory.

```bash
cmake -S simulations/hfir_neutrons -B /tmp/hfir-g4 -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/hfir-g4
for group in 0 1 2; do
  /tmp/hfir-g4/hfir_neutrons bare "$group" 20000 "$((28200+group))" "/tmp/hfir-g4/bare_$group.csv"
done
# Production runs by incident group, history count, and independent seed.
while read -r group histories seed; do
  /tmp/hfir-g4/hfir_neutrons shield "$group" "$histories" "$seed" "/tmp/hfir-g4/shield_$seed.csv"
done <<'RUNS'
0 140000 28400
0 320000 28500
1 140000 28401
1 200000 28501
2 400000 28102
2 50000 28302
2 140000 28402
RUNS
conda activate straxion
export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"
python simulations/hfir_neutrons/reduce.py /tmp/hfir-g4/bare_*.csv
python simulations/hfir_neutrons/reduce.py /tmp/hfir-g4/shield_*.csv
python simulations/hfir_neutrons/fold_rates.py
```

The bare run checks that the reconstructed flux in each source group agrees with the input. Independent shield runs with different seeds can be passed to the reducer together.

## Passive shielding of external atmospheric neutrons

For the same closed shield, the project's sea-level outdoor PARMA spectrum from 0.01 eV to 10 GeV gives **0.01317 neutrons/cm²/s outside and 0.03527 ± 0.00058 inside** (MC standard error only). Defining the reduction factor as outside divided by inside gives **0.374**, or **2.68 times more total scalar flux** at the detector. The four independent shield batches gave inside/outside ratios from 2.59 to 2.75. The vacuum run recovered the input within 0.3 standard errors.

This scenario applies the outdoor spectrum directly at the shield boundary. It contains no HFIR building transport or incoming cosmic muons. Geant4 tracks neutron-initiated showers, including charged particles and their secondaries. The scalar-flux tally counts all neutron path length in the detector-position volume, including repeat crossings. Incident neutrons above 10 MeV account for 99.1% of that tally. Comparing only the flux *arriving* above 10 MeV gives a reduction of 1.43. The actual high-energy spectrum at the HFIR shield is unmeasured in this calculation.

For the existing ambient Ge elastic channel integrated over 10–100 eV reconstructed, the corresponding bare/shield factors are 0.38 (Al→Hf) and 0.39 (Ta→Al). Both sides use the project's Ge recoil response with a 20 MeV cross-section ceiling on **arrival** energy. Primaries up to 10 GeV contribute through downscattering and secondary production. Rates use eight log bins per decade for the transported spectrum. Repeating the fold with four and sixteen bins per decade changed the rates by at most 2.2%. The factors of 200 and 1000 used in the existing figures are independent assumptions. [Energy-group fluxes](../../artifacts/hfir/geant4_ambient_attenuation.csv) · [Elastic rates](../../artifacts/hfir/geant4_ambient_elastic_roi.csv)

To reproduce, use the same build and Python environment as above, including the pinned [PARMA source](../../data/external/parma/MANIFEST.md). Group 3 reads one sampled incident energy in eV per primary and uses analog transport. The other three groups retain the room-field configuration.

```bash
for seed in 39100 39101 39102 39103 39104; do
  mode=shield
  if [ "$seed" = 39100 ]; then mode=bare; fi
  python simulations/hfir_neutrons/ambient.py sample "/tmp/hfir-g4/source_$seed.txt" "$seed" 30000
  /tmp/hfir-g4/hfir_neutrons "$mode" 3 30000 "$seed" "/tmp/hfir-g4/ambient_$seed.csv" analog "/tmp/hfir-g4/source_$seed.txt"
done
python simulations/hfir_neutrons/ambient.py summarize /tmp/hfir-g4/ambient_vacuum_check.csv /tmp/hfir-g4/ambient_39100.csv
python simulations/hfir_neutrons/ambient.py summarize artifacts/hfir/geant4_ambient_attenuation.csv /tmp/hfir-g4/ambient_3910[1-4].csv
python simulations/hfir_neutrons/ambient_roi.py artifacts/hfir/geant4_ambient_elastic_roi.csv /tmp/hfir-g4/ambient_3910[1-4].csv
```
