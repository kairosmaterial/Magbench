"""Pair-weighted MagBench-PES metrics. Only NumPy is required."""
from collections import defaultdict

import numpy as np

from .files import array, dataset, predictions


def metrics(name, states, targets, rows, coverage=None):
    """Use every reference group as supplied, including singletons."""
    if coverage is None:
        coverage = rows
        exclude = set()
    else:
        exclude = {t["structure"] for t, r in zip(targets, coverage, strict=True)
                   if "unsupported" in r}
    groups = defaultdict(list)
    structures = set()
    truth, pred, refs = [], [], []
    force_error = components = unsupported = 0
    all_forces = True
    for state, target, row, mask in zip(states, targets, rows, coverage, strict=True):
        if not state["id"] == target["id"] == row["id"] == mask["id"]:
            raise ValueError("State IDs do not match")
        structure = target["structure"]
        if structure in exclude:
            continue
        structures.add(structure)
        group = target["group"]
        if group is not None:
            groups[group].append(len(truth))
        if target["reference"] and (name != "independent" or group is None):
            raise ValueError("Unexpected reference")
        refs.append(target["reference"])
        n = len(state["numbers"])
        truth.append(float(array(target["energy"], ())) / n * 1000)
        pred.append(row.get("energy", np.nan) / n * 1000)
        unsupported += "unsupported" in row
        if "forces" in target and "forces" in row:
            delta = array(target["forces"], (n, 3)) - np.asarray(row["forces"])
            force_error += float(np.abs(delta).sum())
            components += delta.size
        else:
            all_forces = False

    truth, pred, refs = map(np.asarray, (truth, pred, refs))
    residual = pred - truth
    pairs = eligible = correct = differences = 0
    total_error = 0.0
    for members in groups.values():
        ids = np.asarray(members)
        i, j = np.triu_indices(len(ids), 1)
        a, b = ids[i], ids[j]
        dt = truth[a] - truth[b]
        dp = pred[a] - pred[b]
        valid = np.abs(dt) > 1.0
        pairs += len(dt)
        eligible += int(valid.sum())
        # An unsupported state has NaN energy and cannot contribute a hit.
        correct += int((valid & (np.abs(dp) > 0.01) & (dt * dp > 0)).sum())
        if name == "independent":
            reference = ids[refs[ids]]
            if len(reference) != 1:
                raise ValueError("Expected one fixed reference per group")
            a, b = ids[ids != reference[0]], reference[0]
        differences += len(a)
        total_error += float(np.abs(residual[a] - residual[b]).sum())

    result = dict(states=len(truth), structures=len(structures), groups=len(groups),
                  multi_state_groups=sum(len(g) > 1 for g in groups.values()),
                  pairs=pairs, eligible=eligible, correct=correct, differences=differences,
                  unsupported=unsupported, order_percent=100 * correct / eligible if eligible else None,
                  mae_meV_atom=total_error / differences if differences and np.isfinite(total_error) else None)
    if len(truth) and not unsupported:
        result["energy_mae_meV_atom"] = float(np.abs(residual).mean())
        if all_forces and components:
            result["force_mae_meV_A"] = 1000 * force_error / components
    return result


def evaluate(root, name, folder, coverage=None):
    states, fingerprint = dataset(root, name, "inputs")
    targets, _ = dataset(root, name, "targets")
    filename = f"{name}.jsonl"
    header, rows = predictions(folder / filename, states, fingerprint)
    mask = None
    if coverage is not None:
        _, mask = predictions(coverage / filename, states, fingerprint)
    return dict(metadata=header, **metrics(name, states, targets, rows, mask))
