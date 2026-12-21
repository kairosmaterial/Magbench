# MagBench 240 preview

Protocol 0.3.0-preview.1 retains the five 20% weights. Use a separate environment and run directory. Historical leaderboard scores use v0.2.1. Four [entries](entries/) include cards, scores and file hashes. Their predictions are awaiting public release. See [score replay](RUNNER.md#score-replay) for the external file layout.

MagPT covers 47 materials. The replay checks the complete set of 513 competitors for its covered systems and assigns zero to excluded materials on each applicable task. The other entries use the entire pool.

| Task | Materials | Evaluation |
|---|---:|---|
| Ground state | 240 | 191 original materials plus 49 nonmagnetic controls |
| Model hull | 191 | Selected ground-state energy against 9,424 fixed competitors |
| Phonons | 111 | Selected model configuration and matching seed |
| Exchange J | 172 | Signed DFT moments and DFT geometry |
| Volume dependence of J | 133 | Same DFT branch and volume designs |

## Reproduce the checks

From the repository root, install the test dependencies and assemble the preview. The offline checks use a 23-competitor As–Mn replay, DFT energy checks and synthetic scoring cases. They do not require GPU inference.

```sh
python -m pip install -r requirements-dev.txt
cd preview240
python prepare.py --offline-test
python tests/check.py
```

## Prepare a full run

From preview240, reuse an existing v0.2.3 dataset directory or download the pinned subset below. The preparation script verifies the unchanged files against base.sha256.json and applies the text files in delta. It copies the shared runner into this directory and replaces only the preview modules. Follow [the runner instructions](RUNNER.md) from this directory.

```sh
python -m pip install huggingface_hub
hf download kairosmaterial/Magbench --repo-type dataset --revision 6e75f45b1eff7d7eab6790517303d2ecb9b7ee6d --include 'inputs/*' 'targets/*' --local-dir ../data
python prepare.py --base ../data
```

## Interpretation

Each control contributes 0.20/240 to the total. A control passes when all absolute site moments are at most 0.05 Bohr magnetons within 1 meV/atom of the lowest converged energy. The original magnetic cohort keeps its sign, symmetry and amplitude checks. Exclude explicit convergence failures before ranking. A missing or mismatched property_seed_index invalidates only the phonon score. A failed ground state gives zero for every applicable downstream task.

IDs 225–273 correspond to rows 1–49 of [the evidence table](delta/audit/MP49.csv). The zero labels denote a nonmagnetic assignment based on bulk measurements, with no claim of directly measured site moments. The absence of reference signs identifies the control group. This protocol is not blind. See [relaxations](delta/audit/relax.csv) and [static checks](delta/audit/static.csv) for the sampled states.

The hull uses the selected model energy and the original DFT relaxation energy for each target. Each side independently minimizes mixture energy at fixed composition over the same MP 2023-02-07 pool. Ten entries lacking site moments were excluded. Competitors use single points at fixed MP geometries and moments. This measures stability relative to that fixed pool. Keep negative distances. The sign term contributes 0.5 for agreement on the side of zero, with zero grouped with negative values. The accuracy term is 0.5 times 2 raised to minus the absolute error in meV/atom divided by 10.

Supply raw total energies in eV per cell. The scorer applies MP2020 corrections to both targets and competitors. Use --already-corrected only if both are corrected. Full scoring requires all 9,424 entries in hull_energies.json beside predictions.json. A --hull-system As-Mn diagnostic yields no leaderboard total.

Base data and pilot predictions derive from [Kairos Materials MagBench v0.2.3](https://huggingface.co/datasets/kairosmaterial/Magbench/tree/6e75f45b1eff7d7eab6790517303d2ecb9b7ee6d) under CC BY 2.0. Competitor structures and energies derive from the [Materials Project](https://materialsproject.org/). The preview adds the control calculations, revised target energies and model-specific hull evaluation. Full GPU runs are complete for the three entries. Distributed execution remains unverified.
