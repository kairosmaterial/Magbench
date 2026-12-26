# MagBench model evaluation

Each task contributes 20% of the total. The 49 non-magnetic controls enter only the ground-state task.

| Task | Materials |
|---|---:|
| Ground state | 240 |
| Phase stability | 190 |
| Phonons | 111 |
| Exchange | 168 |
| Magnetovolume coupling | 131 |

## Score replay

The MagBench-Tasks entries have scores and checksums in `entries/`. Their predictions are awaiting public release. Replay requires those external files and the prepared targets. Under a local `results/` directory, each entry uses its card directory name and contains the external files listed in its `sha256.json`. MagPT supplies the 513 competitors required for its covered systems. The remaining entries supply all 9,424.

With those files, run `python replay.py --results /path/to/results` from `preview240/`, or set `MAGBENCH_240_RESULTS` to that directory. Missing predictions cause a skip message for the entry. A size, checksum or score mismatch fails the replay.

## Run a model

Use the prepared inputs, hull_inputs and targets directories. Run these commands from preview240 after preparation.

The bundled Tasks runtime supports checkpoints with the exact tensor names, shapes and data types of its direct-exchange or LoRA architecture. It lacks the magnetic density readout used by the Prophet-Spin entry. That checkpoint and its matching runtime are not public.

Install the runner in a Linux CUDA environment. The reference run used Python 3.11.15, PyTorch 2.5.1+cu121, e3nn 0.5.8, torch-scatter 2.1.2+pt25cu121, OpenEquivariance 0.5.4, ASE 3.28.0, and Phonopy 4.1.0. The runtime also needs Ninja and a CUDA development toolchain for first-use kernel compilation. Set `CUDA_HOME` to the toolkit location. For the reference PyTorch 2.5 and OpenEquivariance 0.5.4 combination, run `python benchmark_runner/operations/patch_oeq_fp32_portable.py` once in the dedicated evaluation environment.

```bash
python -m pip install ./benchmark_runner
export PYTHONPATH="$PWD/benchmark_runner/vendor${PYTHONPATH:+:$PYTHONPATH}"
checkpoint=/path/to/checkpoint.pt
moment_head=/path/to/moment-head.pt

magbench run --inputs inputs --checkpoint "$checkpoint" --moment-head "$moment_head" \
  --output run --stages ground_state
magbench select --inputs inputs --targets targets --run run --output run/selection.json
magbench run --inputs inputs --checkpoint "$checkpoint" --moment-head "$moment_head" \
  --output run --stages hull J magnetovolume phonons --ground-state-barrier run/selection.json
magbench score --targets targets --predictions run/predictions.json --output run/scores.json
```

Supply the checkpoint and the compatible moment-head checkpoint separately. By default the head supplies starting magnitudes for screening and the shortlisted candidates undergo gradient refinement. For a model without a moment head, use `--no-moment-head` in place of `--moment-head "$moment_head"` in both inference commands.

J and the volume derivative use the bilinear exchange readout by default. The readout uses the signed DFT moments and the DFT reference structure. Models without a compatible exchange readout use energy mapping. To request energy mapping explicitly, pass `--exchange-method energy-mapping`. Each material records the method used.

The head adapter retains periodic lattice shifts, adds the two directed half-bond contributions, multiplies the model's moment-product coefficient by the prescribed DFT moment magnitudes, converts eV to meV, and averages equivalent bonds within each prescribed exchange parameter. Both methods use `E = E0 + sum_unique_bonds J*s_i*s_j`, with normalized `s=±1` and positive J favoring AFM. Bonds beyond the model's finite interaction cutoff have J=0.

For the Prophet-Spin entry, use the matching model runtime and add `--head-decides-ground` to both `magbench run` commands. This option requires a moment head. It uses signed 5 μB seeds on the active sites with the element lookup, screens the predicted magnitudes without a floor and predicts moments again at each geometry with the same seeds. FIRE relaxes positions and cell. The option is off by default.

The control cohort uses all sites without a sign reference and a 0.05 μB maximum absolute site moment criterion. Ground-state inference screens at most 32 sign patterns in the supplied cell, enumerating the smaller sign spaces up to global reversal. The screening pool includes the reference sign pattern up to global reversal. The moment head supplies amplitudes when available. A magnetic material fails before relaxation if none of the three lowest screening energies is associated with a symmetry-equivalent reference sign pattern. This precheck uses signs only. Screening and final matching use the same symmetry permutations precomputed on each input DFT cell with spglib at 0.01 Å. By default, if it passes, the three lowest screening energies go to joint FIRE relaxation of all positions, the cell and the designated magnetic-site moments, with up to 500 steps per candidate. In this default mode all other sites keep zero moments during screening and relaxation. A candidate must meet all three limits at the same step: maximum force below 0.05 eV/Å, change in total cell energy below 1 meV and maximum site moment change below 0.05 μB. The cell force is checked using the same force threshold. Save every converged candidate and identify the lowest model energy. A candidate counts as an experimental ground-state match if its magnetic order matches, its final energy is at most 1 meV/atom above that minimum, and no magnetic reference site deviates from the corresponding DFT magnitude by more than 25%. The same lattice symmetry permutation applies to order and magnitudes. Use the lowest-energy candidate meeting all three conditions. The hull uses the selected candidate’s energy directly.

The `magbench select` command records completion of the entire ground-state cohort before properties start. A material without a passing candidate skips every property. Hull uses the selected candidate’s final model energy. Phonons first refine positions and cell with the selected model moments held fixed. Refinement targets a maximum atomic force and cell generalized force below 0.01 eV/Å, with a 500-step cap. Use the last frame at the cap and record the residual forces and convergence status. Phonons use that refined geometry, the same frozen model moments, the prescribed supercell and reference q points. J readout and volume–exchange coupling use the DFT reference geometry and hold the signed DFT moments fixed in the original atom order. Energy mapping is available for models without a compatible readout and evaluates the prescribed DFT design geometries and sign patterns at fixed DFT magnitudes. Volume coupling uses isotropic strains about the DFT reference volume and a fit versus ln(V/V0).

Use `--materials 007 221` for a ground-state diagnostic or a JSON `--config` to run diagnostics. The canonical defaults are in `magbench/physics.py`. Diagnostic overrides are not comparable leaderboard submissions. `run.json` fingerprints checkpoint, inputs, settings and method; successful stages resume only when these match. Inference failures remain explicit in `errors.json` and score zero.

## Scoring

- Ground state: symmetry-equivalent signs/global reversal, with a collapse threshold of max(0.001 μB, 10% of the reference site magnitude).
- Hull uses the selected stage-one energy against a new model-specific mixture at each composition. The full pool covers 9,424 fixed-spin entries across 180 systems. MagPT uses all competitors of its supported systems. DFT target energies come from original relaxations. Apply MP2020 corrections to both targets and competitors.
- Phonons: stable if minimum over supplied mesh and band q-points is ≥−0.1 THz; stable materials score `0.5 + 0.5 * 2**(-W1/1.0)`, W1 in THz, from the weighted signed frequency distribution. Materials below the stability threshold score zero.
- J combines two equally weighted scores. For signs, average sign matches over parameters with `abs(J_DFT) >= 0.2 meV`, normalizing the weights over those parameters. If none qualify, the sign contribution is zero. For numerical accuracy, use `2**(-RMS(abs(error)/max(0.2*abs(reference),0.2 meV)))` with a weighted RMS over all parameters. Shells 1 through 5 have weights 3, 2.5, 2, 1.5 and 1. Each later shell has weight 1. Split each shell weight equally across its parameters.
- Volume coupling combines two equally weighted scores. For signs, take the fraction of matching signs among slopes with `abs(DFT dJ/dlnV) >= 1 meV`. If none qualify, the sign contribution is zero. For numerical accuracy, use `2**(-RMS(abs(error)/max(0.2*abs(reference),1 meV)))` with an equally weighted RMS over all slopes.

A missing required parameter makes that material's entire corresponding dimension zero. Scores are averaged per material, not across all bonds pooled together. Different fixed cohorts mean a material's total contribution depends on its dimension memberships.

## MagBench-PES

All three MagBench-PES sets are available in [kairosmaterial/Magbench on Hugging Face](https://huggingface.co/datasets/kairosmaterial/Magbench/tree/97b0a734c8a2c502cb11eab9b1c06c2c52faf49b/pes). Download the inputs, targets and manifest from the repository root.

```bash
hf download kairosmaterial/Magbench --repo-type dataset --revision 97b0a734c8a2c502cb11eab9b1c06c2c52faf49b --include "pes/*" --local-dir data
```

Use Python 3.11 or later. Scoring requires only NumPy. Prediction also requires ASE and the model dependencies.

The Prophet-Spin checkpoint and its matching runtime are not public. For now, run prediction with your own checkpoint and adapter. Replace `my_model:factory` with the Python module and factory for your adapter.

```bash
python -m pes predict --adapter my_model:factory --data data/pes \
  --checkpoint checkpoint.pt --output predictions
python -m pes score --data data/pes --predictions predictions
```

For Prophet-Spin, put the matching model runtime on the Python path ahead of any Tasks vendor directory. The checkpoint requires the magnetic density readout and strict weight loading. Supply the energy checkpoint alone. The model receives signed final DFT moments at fixed geometry. There is no moment prediction or relaxation.

```bash
export PYTHONPATH="/path/to/model-runtime${PYTHONPATH:+:$PYTHONPATH}"
python -m pes predict --data data/pes --checkpoint checkpoint.pt \
  --output predictions --device cuda --batch-size 32 --efs
python -m pes score --data data/pes --predictions predictions
```

Both commands default to all three sets. Add `--set core`, `--set independent` or `--set third` to select one. Omit `--efs` for energy alone. Add `--resume` to repeat a prediction command after interruption. The runner checks the metadata and reuses complete rows in input order. Use a separate output directory for each model and axis.

### Prediction adapters

Use `--adapter module:factory` for a trusted Python factory called as `factory(checkpoint, device=device)`. As in the Tasks runner, implement `energy(atoms, moments)` and optionally `efs(atoms, moments)`. The first returns a cell energy and the second returns a dictionary with energy, forces and optional stress. The runner accepts ASE six-component stress or a full tensor. An adapter with `predict_batch(items, efs=...)` receives a list of ASE atoms and moment array pairs and returns one dictionary per pair, in order.

Moments are signed scalars by default. Set `vector_moments = True` on the adapter for Cartesian vectors. The runner puts the signed values along `--axis x`, `--axis y` or `--axis z` (default). Set `elements` to the supported atomic numbers or implement `unsupported_reason(atoms, moments)` returning a reason string or `None`. Mark every state outside coverage. For MagPT, apply the protocol's coverage rule to the whole structure. Unexpected model failures stop prediction.

### Files

The data directory contains `manifest.json`, keyed by relative file path with `bytes`, `sha256` and `rows`. The `inputs/` and `targets/` directories each contain `core.jsonl`, `independent.jsonl` and `third.jsonl`. Use one JSON object per state in the same order throughout. Prediction reads only the manifest and inputs.

| Record | Fields and units |
|---|---|
| Input | `id` string, `cell` with three lattice vectors as rows in Å, `numbers` with N atomic numbers, Cartesian `positions` in Å (N × 3), signed `moments` in μB (N). All cells are periodic in three directions. |
| Target | `id`, integer `structure`, integer or null `group`, boolean `reference` marking the fixed ferromagnetic state, cell `energy` in eV, `forces` in eV/Å (N × 3), `stress` in eV/Å³ (3 × 3) on the first two sets. |
| Prediction header | `input_sha256`, `checkpoint_sha256`, `adapter`, `axis`, `batch_size`, `efs`. |
| Prediction row | `id`, `energy` and optional `forces` and `stress` in the target units and shapes. For an unsupported state give only `id` and a nonempty `unsupported` reason. |

Predictions use the same three filenames under the output directory, with the header on the first line. The scorer rejects missing, duplicate or reordered rows. It prints JSON keyed by set.

### Pair counts and scores

| Set | States | Groups | All pairs | Eligible | Differences |
|---|---:|---:|---:|---:|---:|
| Core | 13,031 | 177 | 3,998 | 2,644 | 3,998 |
| Independent | 2,231 | 284 | 7,051 | 4,653 | 1,515 |
| Compositions absent from training | 2,247 | 387 | 6,760 | 5,497 | 6,760 |

Divide each cell energy by the atom count. Compare every unordered pair within each non-null group once. For DFT gaps above 1 meV/atom, count a hit only for the correct sign and a predicted gap above 0.01 meV/atom in magnitude. Ties and unsupported pairs stay in the denominator as errors.

Use all within-group pairs for energy-difference MAE on the core and third sets, including small DFT gaps. Only 361 third-set groups have multiple states. On the independent set, compare each non-reference state with its group's fixed ferromagnetic reference. Average absolute errors over differences. An unsupported required state makes the MAE undefined. Complete predictions also give the state-mean energy error in meV/atom and, with forces, the component-mean force error in meV/Å.

Copy `order_percent` and `mae_meV_atom` from each full-set score into that set's `results` under the entry key in `preview240/pes.json`. Keep undefined MAEs as `null`. Check the denominators before submitting.

For the comparison on MagPT-supported structures, repeat scoring with `--coverage magpt-predictions` pointing to MagPT's z-axis predictions. This excludes any structure with an unsupported state in those files, including states outside the comparison groups. Record `correct` and `mae_meV_atom` in `magpt_subset.results`. Use the same selection for `magpt_subset.axes` with separate MagPT predictions along x, y and z.
