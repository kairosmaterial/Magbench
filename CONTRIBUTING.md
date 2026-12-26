# Submit a model

Use a separate directory under `preview240/entries/<key>/` for each evaluated checkpoint. Use the same key for its MagBench-PES results and external files.

## Entry files

For MagBench-PES only, set `pes_only` to `true` in `card.json` and include the results in `preview240/pes.json`. Omit the task methods, `head_decides_ground`, `scores.json` and `sha256.json`. The full format below applies to MagBench-Tasks.

| File | Contents |
|---|---|
| `card.json` | Model name, training data, weights, moment and exchange methods, and release status |
| `scores.json` | Scorer output with per-material results, task means, pass counts, hull coverage and total |
| `sha256.json` | Byte size and SHA256 digest for the score file and each external file |

Describe how the checkpoint was trained, its source and licence, the moment convention and any known coverage or training overlap limits. Set `head_decides_ground` to indicate whether a moment head determines the ground-state moments at each geometry. Include the checkpoint digest and the moment-head digest when applicable. The [entry directories](https://github.com/kairosmaterial/Magbench/tree/main/preview240/entries) show the fields used by each model.

## MagBench-PES

All three MagBench-PES sets are available in [kairosmaterial/Magbench on Hugging Face](https://huggingface.co/datasets/kairosmaterial/Magbench/tree/97b0a734c8a2c502cb11eab9b1c06c2c52faf49b/pes). Download the inputs, targets and manifest from the repository root.

```bash
hf download kairosmaterial/Magbench --repo-type dataset --revision 97b0a734c8a2c502cb11eab9b1c06c2c52faf49b --include "pes/*" --local-dir data
```

See the [runner guide](https://github.com/kairosmaterial/Magbench/blob/main/preview240/RUNNER.md#magbench-pes) for the `python -m pes predict` and `python -m pes score` commands. Provide the three prediction files separately for review. Use the full-set scores and include the common MagPT subset results.

In [the PES results](https://github.com/kairosmaterial/Magbench/blob/main/preview240/pes.json), include the model key in each set's results. Report order accuracy as a percentage and energy-difference MAE in meV/atom. MagPT has a separate coverage rule and no full-set MAE.

## MagBench-Tasks prediction files

Host the predictions separately and provide their location for review. The listed models' predictions await public release. Arrange the downloaded files under `results/<key>/` for replay.

| File | Contents |
|---|---|
| `predictions.json` | Ground-state candidates and property predictions by material ID |
| `hull_energies.json` | Total energy in eV per supplied competitor cell, keyed by entry ID |
| `phonons.jsonl` | One record per spectrum with a three-digit material ID in `id` and named arrays in `arrays` |

## Replay

Prepare the targets using the [preparation instructions](https://github.com/kairosmaterial/Magbench/tree/main/preview240). From the repository root run the following commands.

```sh
python scripts/check_cards.py
python scripts/check_datasets.py
python preview240/replay.py --results /path/to/results
python scripts/build_site.py
```

Replay checks file sizes and digests, reconstructs the spectra, runs the scorer and compares the score file byte for byte. Missing external files produce a skip message. Check that the entry printed its total and digest before reporting a successful replay. The site build checks the stored scores without running inference.
