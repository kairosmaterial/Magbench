"""Inference on fixed structures and signed final moments."""
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

import numpy as np

from .files import dataset, digest, predictions, validate


def prophet(checkpoint, device):
    runner = Path(__file__).resolve().parents[1] / "benchmark_runner"
    sys.path.insert(0, str(runner))
    # The Tasks vendor snapshot cannot load the magnetic density readout.
    try:
        from prophet_spin import adapter as runtime_adapter
        if not hasattr(runtime_adapter, "load_state"):
            raise ImportError
    except ImportError as exc:
        raise ImportError("Use the matching Prophet-Spin runtime with strict weight loading") from exc
    from magbench.adapters import ProphetSpinV1
    from prophet_spin.graph import sample_from_atoms

    class BatchedProphet(ProphetSpinV1):
        def predict_batch(self, items, efs):
            rt = self.runtime
            batch = rt._batch([sample_from_atoms(a, m) for a, m in items])
            if not efs:
                return [{"energy": e} for e in rt.model.forward_energy(batch).tolist()]
            with self.torch.no_grad():
                out = rt.model(batch)
            forces = out["forces"].split([len(a) for a, _ in items])
            return [dict(energy=e, forces=f.tolist(), stress=s.tolist())
                    for e, f, s in zip(out["energy"].tolist(), forces,
                                       out["stress"].reshape(-1, 3, 3), strict=True)]

    return BatchedProphet(checkpoint, device=device)


def batch(adapter, states, axis, efs):
    from ase import Atoms
    from ase.stress import voigt_6_to_full_3x3_stress

    items, indices = [], []
    rows = [{"id": state["id"]} for state in states]
    for i, state in enumerate(states):
        atoms = Atoms(numbers=state["numbers"], positions=state["positions"],
                      cell=state["cell"], pbc=True)
        moments = np.asarray(state["moments"], dtype=float)
        if getattr(adapter, "vector_moments", False):
            moments = moments[:, None] * np.eye(3)["xyz".index(axis)]
        missing = set(state["numbers"]) - set(getattr(adapter, "elements", state["numbers"]))
        if missing:
            rows[i]["unsupported"] = f"Unsupported atomic numbers {sorted(missing)}"
            continue
        if hasattr(adapter, "unsupported_reason"):
            reason = adapter.unsupported_reason(atoms, moments)
            if reason is not None:
                rows[i]["unsupported"] = reason
                continue
        items.append((atoms, moments))
        indices.append(i)

    if items and hasattr(adapter, "predict_batch"):
        outputs = adapter.predict_batch(items, efs=efs)
    else:
        outputs = (adapter.efs(a, m) if efs else {"energy": adapter.energy(a, m)}
                   for a, m in items)
    for i, result in zip(indices, outputs, strict=True):
        rows[i]["energy"] = float(result["energy"])
        if efs:
            rows[i]["forces"] = np.asarray(result["forces"]).tolist()
            if "stress" in result:
                stress = np.asarray(result["stress"])
                if stress.shape == (6,):
                    stress = voigt_6_to_full_3x3_stress(stress)
                rows[i]["stress"] = stress.tolist()
    for row, state in zip(rows, states):
        validate(row, state)
    return rows


def run(args, names):
    if args.batch_size < 1:
        raise ValueError("Batch size must be positive")
    factory = prophet
    if args.adapter != "prophet-spin":
        module, attr = args.adapter.split(":")
        factory = getattr(importlib.import_module(module), attr)
    checkpoint = digest(args.checkpoint)
    adapter = factory(str(args.checkpoint), device=args.device)
    args.output.mkdir(parents=True, exist_ok=True)
    for name in names:
        states, fingerprint = dataset(args.data, name, "inputs")
        header = dict(input_sha256=fingerprint, checkpoint_sha256=checkpoint, axis=args.axis,
                      adapter=args.adapter, efs=args.efs, batch_size=args.batch_size)
        path = args.output / f"{name}.jsonl"
        done = []
        if path.exists():
            if not args.resume:
                raise FileExistsError(f"Use --resume or a new output directory for {path}")
            _, done = predictions(path, states, fingerprint, header)
        # Keep the last complete prefix until the replacement is verified.
        dest = path.with_suffix(".tmp") if path.exists() else path
        expected = hashlib.sha256()
        with dest.open("wb") as stream:
            def write(row):
                line = (json.dumps(row, allow_nan=False) + "\n").encode()
                stream.write(line)
                expected.update(line)

            write(header)
            for row in done:
                write(row)
            for start in range(len(done), len(states), args.batch_size):
                rows = batch(adapter, states[start:start + args.batch_size], args.axis, args.efs)
                for row in rows:
                    write(row)
                if (start - len(done)) % (8 * args.batch_size) == 0:
                    stream.flush()
                    print(name, start + len(rows), "/", len(states), flush=True)
            stream.flush()
            os.fsync(stream.fileno())
        if digest(dest) != expected.hexdigest():
            raise OSError(f"Prediction write failed for {dest}")
        if dest != path:
            dest.replace(path)
        print(name, len(states), "complete", flush=True)
