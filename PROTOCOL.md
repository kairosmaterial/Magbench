# MagBench protocol

## MagBench-Tasks

Protocol 0.3.0-preview.2 uses 191 magnetic materials with experimentally established collinear structures and 49 controls reported as non-magnetic in bulk measurements. Each task score averages the material scores over its fixed cohort. The total is the arithmetic mean of the five task scores.

| Task | Materials | Weight |
|---|---:|---:|
| Magnetic ground state | 240 | 20% |
| Magnetic phase stability | 190 | 20% |
| Phonon spectrum | 111 | 20% |
| Magnetic exchange | 168 | 20% |
| Magnetovolume coupling | 131 | 20% |

Preview.2 excludes KCoF₃ (080) from phase stability, CoO (033), KCoF₃ (080), Mn₂Au (108) and Nb₂Co₄O₉ (208) from exchange, and Mn₂Au and Nb₂Co₄O₉ from magnetovolume coupling. These entries remain in the ground-state task. Excluded scores are null and do not enter the task mean.

## Inputs and selection

The supplied cells fix the composition, periodicity and atom order. Relaxation may change the lattice and positions within that cell. The magnetic inputs include the experimental signs and their symmetry permutations. Controls use all sites without a sign reference. Targets provide the reference amplitudes for selection and signed DFT moments for exchange. Property calculations use the supplied designs, supercells and q-point sampling.

### Sign screening

Fix the first magnetic sign to +1 to remove global-reversal duplicates. For up to six magnetic sites, enumerate tails in the order of `itertools.product((1,-1), repeat=n-1)`, capped at 32 states. For more than six sites, start with all +1 and draw unique tails using NumPy `default_rng(20261118)` until 32 states exist. For magnetic materials, normalize the supplied reference sign pattern by its first sign and replace the last seed with it if it is absent. Use at most 32 patterns in the supplied cell.

The default seed amplitude is 3 μB. Inactive sites remain zero. With a moment predictor, use its amplitudes while preserving the candidate signs. Without one, optimize the moments at fixed geometry under the sign bounds using the delivered projected Adam procedure. Its defaults are 500 steps, learning rate 0.04, projected-gradient tolerance 0.001 eV/μB, beta1=0.9, beta2=0.999, epsilon=1e-8, and moment bound ±8 μB. Positive/negative seed signs constrain moments to [0,8]/[-8,0]. Zero signs fix them to zero. Return the lowest-energy visited moments if the step cap is reached. Evaluate screening energies at the resulting moments.

Prophet-Spin uses the moment head at each geometry. Screening uses signed 5 μB seeds with the element lookup and keeps the predicted magnitudes without a floor. Relaxation keeps the seeds fixed while the head predicts the moments again at each geometry. Both mMACE entries and MagPT minimise energy with respect to moments.

Sort by energy, breaking ties by seed index, and take the first three states. A magnetic material fails before joint relaxation if none has reference-equivalent signs under a recorded crystal symmetry permutation or global reversal. This precheck tests signs only. The permutations are precomputed with spglib at 0.01 Å symmetry tolerance.

### Relaxation and matching

ASE FIRE relaxes the positions and cell for each shortlisted state for up to 500 steps. The gradient route also relaxes active moments with SpinCellFilter, using 0.5 Å/μB as the coordinate scale and clipping moments to ±8 μB. The head route uses FrechetCellFilter.

A candidate must satisfy all four limits at the same step. Energy and moment changes compare consecutive steps.

| Quantity | Required value |
|---|---:|
| Maximum atomic force | &lt; 0.05 eV/Å |
| Maximum generalised cell force | &lt; 0.05 eV/Å |
| Absolute change in total cell energy | &lt; 0.001 eV |
| Maximum absolute change in a site moment | &lt; 0.05 μB |

Consider only converged candidates within 1 meV/atom of the lowest converged energy, including the boundary. Select the first match in order of increasing energy, breaking ties by seed index. A magnetic match requires the experimental signs under one symmetry permutation and optional global reversal. Under that same permutation, each magnetic-site magnitude must meet the supplied minimum (the larger of 0.001 μB and 10% of the reference magnitude) and be within 25% of its DFT value. Controls require every absolute site moment to be at most 0.05 μB.

A match scores one. Failure scores zero for every applicable task. The selection step requires a result or recorded failure for every material before properties start. It records the passing seed and signed DFT moments. Controls enter only the ground-state task.

## Magnetic phase stability

The pool contains 9,424 Materials Project competitors at their stored structures and moments across 180 systems. MagPT evaluates all 513 competitors required by its 31 supported magnetic materials. Each other entry evaluates the entire pool.

Use the selected candidate's energy for the model and the original relaxation energy for DFT. Each side uses its own energies with MP2020 corrections on both targets and competitors. Subtract the minimum energy per atom of a composition-balanced mixture of competitors from the corrected target energy per atom. Keep negative distances and set absolute distances below 1e-10 eV/atom to zero. The DFT distances are supplied with the targets.

Let D be the absolute difference between the two distances in meV/atom.

```
S_hull = 0.5 * I[(h_model > 0) == (h_DFT > 0)] + 0.5 * 2^(-D/10).
```

Zero belongs to the on-or-below-hull class. A missing or invalid target prediction scores zero. A complete run requires all competitor energies in the applicable pool.

## Phonons

The property seed must match the selected seed. Start with the selected relaxed candidate and its model moments. Hold these moments fixed and refine positions and cell with FIRE to maximum atomic and generalized cell force <0.01 eV/Å, capped at 500 steps. Use the last frame at the cap, recording residuals and convergence. Use the supplied supercell, primitive matrix, masses, displacement distance, frequency conversion factor and symmetry tolerance per material. If spglib reports `spacegroup search failed`, keep the actual geometry and use displacements without point-group reduction.

Subtract the undisplaced supercell residual forces, then remove the mean force of each displaced supercell. Produce and symmetrize force constants using Phonopy, including its translational acoustic sum rule. No non-analytical correction is applied. Use the supplied mesh and band q points in their exact order. Q points can differ from reference by reciprocal lattice integers within 1e-8. Frequency-array shapes must match and all values must be finite.

Take the minimum frequency across mesh and band samples. If it is below −0.1 THz, `S_phonons=0`. Otherwise use the following score.

```
S_phonons = 0.5 + 0.5 * 2^(-W1 / 1 THz).
```

W1 is the Wasserstein-1 distance between signed model and DFT mesh-frequency distributions. Repeat each reference mesh weight across all branches and normalize to sum one. The band samples enter stability but not W1. Missing files, invalid sampling or nonfinite frequencies give zero.

## Exchange convention and admissible routes

J and dJ/dlnV use the supplied original DFT reference geometry and signed DFT moments. All parameters use the following convention.

```
E = E0 + sum_unique_physical_bonds J_k * s_i * s_j,   s_i = ±1.
```

Each periodic physical bond is counted once. Positive J favors antiferromagnetism. Bond entries are `[atom_i,atom_j,integer_shift_of_j,parameter_index]` with zero-based indices. Parameter arrays follow the supplied `parameter_index` order. J already includes the moment magnitude product.

The runner supports energy mapping and an equivalent exchange readout. Prophet-Spin uses a bilinear readout. Both mMACE entries and MagPT use energy mapping. The default requests `exchange-head`. Unsupported readout falls back to energy mapping. Each prediction records the route actually used.

For energy mapping, map fixed DFT moment magnitudes from the starting cell to each unchanged design geometry, then multiply by each prescribed state sign. The lattice transform must be integer within 0.003 and the same-species sites must match within 0.25 Å after periodic wrapping. A signed design site with magnitude below 0.001 μB fails. Evaluate every prescribed state at fixed moments. Build the matrix from one offset column per `offset_cells` entry and the supplied state features, dividing features and total energy by that state's atom count. Scale columns by their norm with a floor of 1e-12. Require full matrix rank at tolerance 1e-9. Solve least squares with `rcond=1e-10`, undo the column scaling, discard offset coefficients, and multiply energy coefficients by 1000 for meV.

For readout, retain periodic lattice shifts, combine reverse directed half-bond contributions, convert eV coefficients and fixed DFT magnitude products into meV in the normalized-sign convention, and average equivalent physical bonds for each prescribed parameter. Finite-range unsupported bonds may have J=0. Missing in-range terms must not be silently dropped.

For volume coupling, use the supplied isotropic volume deltas (−0.01, −0.005, +0.005, +0.01), scale cell lengths by `(1+delta)^(1/3)` at fixed fractional coordinates and fixed signed DFT moments, and evaluate the same exchange route at each volume and at zero. With `x=ln(1+delta)`, solve `J(delta)-J(0) = a*x + b*x²` by least squares with `rcond=None`. The slope a is dJ/dlnV in meV. Do not substitute a different zero-strain fit.

## J score

For each parameter k, set `u_k=abs(J_model,k-J_DFT,k)/max(0.2*abs(J_DFT,k),0.2 meV)`. Shells 1–5 have weights 3, 2.5, 2, 1.5, 1. Every outer shell has weight 1. Divide a shell's weight equally among its parameters to obtain w_k. The accuracy error is `R=sqrt(sum(w_k*u_k²)/sum(w_k))` over all parameters.

For signs, retain parameters with `abs(J_DFT,k) >= 0.2 meV`, normalize their weights over that subset, and take the weighted fraction A of exactly matching signs. A=0 when no parameter qualifies.

```
S_J = 0.5*A + 0.5*2^(-R).
```

A missing, nonfinite or wrong-length parameter array gives the entire material J dimension zero. Parameter-index and shell metadata must be valid.

## dJ/dlnV score

For slope t_k, set `u_k=abs(t_model,k-t_DFT,k)/max(0.2*abs(t_DFT,k),1 meV)` and `R=sqrt(mean(u_k²))` over all parameters with equal weight. A is the equal-weight fraction of matching signs among slopes with `abs(t_DFT,k) >= 1 meV`, or zero if none qualifies.

```
S_dJ/dlnV = 0.5*A + 0.5*2^(-R).
```

A missing, nonfinite or wrong-length slope array gives the entire material slope dimension zero. The implementation caps the exponent error at 1075 before `exp2` in all continuous accuracy terms.

## Total and ranking

For dimension d with fixed cohort C_d, let `M_d = sum(S_i,d for i in C_d)/len(C_d)`. Report the dimension contribution `0.20*M_d`. Total is the sum of the five contributions. The ground-state gate is applied before each property score. Each material has equal weight within its cohort. Materials outside a property cohort have no score for that property.

Identical totals are ordered by model key.

## Reproducibility

The runner fingerprints the checkpoint, moment head, inputs, settings and exchange route. A resumed run must match the stored fingerprint and property stages must use the same selection. Keep the converged candidates, failed attempts, selected seeds, property outputs and method records. The runner guide lists the reference environment and replay commands.

## MagBench-PES

The three sets have no reduced formula in common. Keep the periodic geometry and the signed final DFT moments fixed. Evaluate each state once. Convert each total energy from eV per cell to meV per atom before taking differences.

| Set | Structures | States | Groups | All pairs | Eligible pairs | Differences |
|---|---:|---:|---:|---:|---:|---:|
| Core | 188 | 13,031 | 177 | 3,998 | 2,644 | 3,998 |
| Independent | 289 | 2,231 | 284 | 7,051 | 4,653 | 1,515 |
| Compositions absent from training | 387 | 2,247 | 387 | 6,760 | 5,497 | 6,760 |

Use the supplied groups. A state with a null group contributes only to the single-state metrics. For ordering, take each unordered pair within a group once. A pair is eligible when the absolute DFT gap exceeds 1 meV/atom. Count it as correct only if the predicted gap has the same sign and its magnitude exceeds 0.01 meV/atom. Ties and pairs with an unsupported state count as wrong. Divide the number correct by the number eligible across the set and multiply by 100.

For the energy-difference MAE, take the absolute error of each signed difference, including differences below the ordering threshold. Average over differences with equal weight. If any required energy is unsupported, the MAE is undefined.

- Core uses all pairs in the groups with compatible calculation protocols.
- Independent covers 112 compounds after excluding reduced formulas found in the core. Use the selected magnetic states and subtract the fixed contributor-tagged ferromagnetic reference from each other state in the same group. Ordering still uses all eligible pairs.
- Compositions absent from training uses all pairs within each structure. The 361 structures with multiple states contribute pairs. The 26 singletons contribute only to single-state metrics.

The additional energy MAE is the mean absolute per-atom error over all states, with no fitted offset. Force MAE averages the absolute Cartesian component errors over all atoms in all states. These metrics require complete predictions of the corresponding quantity.

### Files and commands

All three MagBench-PES sets are available in [kairosmaterial/Magbench on Hugging Face](https://huggingface.co/datasets/kairosmaterial/Magbench/tree/97b0a734c8a2c502cb11eab9b1c06c2c52faf49b/pes). Download the inputs, targets and manifest from the repository root.

```bash
hf download kairosmaterial/Magbench --repo-type dataset --revision 97b0a734c8a2c502cb11eab9b1c06c2c52faf49b --include "pes/*" --local-dir data
```

The Prophet-Spin checkpoint and its matching runtime are not public. For now, run prediction with your own checkpoint and adapter. Replace `my_model:factory` with your adapter factory.

```bash
python -m pes predict --adapter my_model:factory --data data/pes --checkpoint checkpoint.pt --output predictions --batch-size 32
python -m pes score --data data/pes --predictions predictions
```

Each set uses one JSON Lines file under each of `inputs/` and `targets/`. The input fields are `id`, `cell`, `numbers`, `positions` and `moments`. Targets contain `id`, `structure`, `group`, `reference`, `energy`, `forces` and, when available, `stress`. Predictions start with a metadata line and give an energy or an explicit unsupported reason for every ID in order. A missing row invalidates the file. The runner guide gives units and adapter details.

Enter the full-set `order_percent` and `mae_meV_atom` under the model key in each set's `results` in `preview240/pes.json`. Use JSON `null` for an undefined MAE. Compare models on a common supported subset separately.

### MagPT coverage

Every element must occur in MagPT training and every site with a nonzero reference moment must have spin support. For MagBench-PES this condition applies across all states of a structure. MagPT uses collinear moments along the Cartesian z axis. Unsupported materials receive zero on each applicable task. Unsupported pairs count as incorrect for order accuracy. Energy-difference MAE is defined only on the supported subset.
