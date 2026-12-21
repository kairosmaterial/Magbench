# MagBench

[MagBench-Tasks](https://kairosmaterial.github.io/Magbench/) and [MagBench-PES](https://kairosmaterial.github.io/Magbench/pes.html) evaluate magnetic interatomic potentials.

## MagBench-Tasks

Protocol 0.3.0-preview.1 covers 191 magnetic materials and 49 non-magnetic controls. Each task contributes 20% of the total. The table shows task means and ground-state pass counts.

| Model | Total | Ground state (240) | Phase stability (191) | Phonons (111) | Exchange (172) | Magnetovolume (133) | Magnetic / 191 | Controls / 49 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Prophet-Spin](preview240/entries/prophet-spin/card.json) | 0.598 | 0.788 | 0.641 | 0.770 | 0.425 | 0.367 | 160 | 29 |
| [mMACE (public)](preview240/entries/mmace-public/card.json) | 0.335 | 0.592 | 0.239 | 0.388 | 0.244 | 0.214 | 118 | 24 |
| [mMACE (fine-tuned)](preview240/entries/mmace-fine-tuned/card.json) | 0.321 | 0.550 | 0.207 | 0.369 | 0.220 | 0.258 | 113 | 19 |
| [MagPT](preview240/entries/magpt/card.json) | 0.084 | 0.146 | 0.064 | 0.137 | 0.036 | 0.038 | 22 | 13 |

MagPT supports 47 of 240 materials and 457 of 2,644 core pairs, 83 of 4,653 independent pairs and 603 of 5,497 pairs in the third set, with all other materials and pairs scoring zero.

Prophet-Spin predicts moments at each geometry with its moment head. MagPT and both mMACE entries minimise the energy with respect to the moments. The public entry uses PSDI v2.0. The benchmark authors fine-tuned PSDI v1.0 on ELEMENTA-Spin for 320,954 of 402,753 scheduled updates. The fine-tuned weights have not yet been released.

The [protocol](PROTOCOL.md) describes selection and the model-specific hull with 9,424 fixed competitors. The [runner guide](preview240/RUNNER.md) documents the optional head route.

The [model records](preview240/entries/) include cards, scores and checksums. The prediction files are awaiting public release. [Score replay](preview240/RUNNER.md#score-replay) requires external predictions and the prepared targets.

## MagBench-PES

The [runner guide](preview240/RUNNER.md#magbench-pes) describes prediction and scoring.

All three MagBench-PES sets are available in [kairosmaterial/Magbench on Hugging Face](https://huggingface.co/datasets/kairosmaterial/Magbench/tree/97b0a734c8a2c502cb11eab9b1c06c2c52faf49b/pes). Download the inputs, targets and manifest from the repository root.

```bash
hf download kairosmaterial/Magbench --repo-type dataset --revision 97b0a734c8a2c502cb11eab9b1c06c2c52faf49b --include "pes/*" --local-dir data
```

Models receive signed final DFT moments. The three sets cover 188 core materials, 112 independent compounds and 387 structures with compositions absent from Prophet-Spin training. We did not screen the third set against the pretraining data of the public mMACE checkpoint. [Results](preview240/pes.json) give the percentage of state pairs ordered correctly for DFT gaps above 1 meV/atom and the mean absolute error of energy differences in meV/atom.

MagPT uses the Cartesian z axis. Its full-set energy-difference MAE is undefined because some pairs lack predictions. We did not screen the sets for overlap with MagPT training data.

We plan to deposit ELEMENTA-Spin, the split and the evaluation results on Hugging Face on publication.

## Evaluation and site

[Prepare the benchmark](preview240/README.md) from the pinned base data and follow the [runner guide](preview240/RUNNER.md). See [submissions](CONTRIBUTING.md) for the result format.

From the repository root, run the checks and build the site in `site/dist/`.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/build_site.py
```

## License

The [code licence](LICENSE) is MIT. Benchmark data use CC BY 2.0.
