"""Shared data checks. Prediction never needs the target file."""
import hashlib
import json
import re

import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def array(value, shape):
    a = np.asarray(value)
    if a.shape != shape or a.dtype.kind not in "iuf" or not np.isfinite(a).all():
        raise ValueError(f"Expected finite numbers with shape {shape}")
    return a


def dataset(root, name, part):
    key = f"{part}/{name}.jsonl"
    entry = json.loads((root / "manifest.json").read_text())[key]
    path = root / key
    if path.stat().st_size != entry["bytes"] or digest(path) != entry["sha256"]:
        raise ValueError(f"Data mismatch for {key}")
    with path.open() as stream:
        rows = [json.loads(line) for line in stream]
    if not rows or len(rows) != entry["rows"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"Wrong row count or duplicate state in {key}")
    if part == "inputs":
        for r in rows:
            n = len(r["numbers"])
            z = array(r["numbers"], (n,))
            if not n or z.dtype.kind not in "iu" or min(z) < 1 or max(z) > 118:
                raise ValueError("Invalid atomic numbers")
            array(r["positions"], (n, 3))
            array(r["cell"], (3, 3))
            array(r["moments"], (n,))
    return rows, entry["sha256"]


def validate(row, state):
    if row["id"] != state["id"]:
        raise ValueError("Missing, duplicate or out-of-order prediction")
    if "unsupported" in row:
        if (set(row) != {"id", "unsupported"} or not isinstance(row["unsupported"], str)
                or not row["unsupported"].strip()):
            raise ValueError("Expected an unsupported reason without predictions")
        return
    array(row["energy"], ())
    if "forces" in row:
        array(row["forces"], (len(state["numbers"]), 3))
    if "stress" in row:
        array(row["stress"], (3, 3))


def predictions(path, states, fingerprint, resume=None):
    with path.open() as stream:
        header = json.loads(next(stream, "{}"))
        if (header.get("input_sha256") != fingerprint
                or not re.fullmatch("[a-f0-9]{64}", header.get("checkpoint_sha256", ""))
                or header.get("axis") not in ("x", "y", "z")
                or (resume is not None and header != resume)):
            raise ValueError("Prediction metadata mismatch")
        rows = []
        for line in stream:
            if not line.endswith("\n"):
                if resume is not None:
                    break  # Only complete lines are committed during prediction.
                raise ValueError("Truncated prediction file")
            if len(rows) == len(states):
                raise ValueError("Extra prediction")
            row = json.loads(line)
            validate(row, states[len(rows)])
            rows.append(row)
    if resume is None and len(rows) != len(states):
        raise ValueError("Incomplete predictions")
    return header, rows
