"""Fixed-spin inference and independent composition-conserving model hulls."""
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
from scipy.optimize import linprog


def read(p):
    def pairs(items):
        d = dict(items)
        if len(d) != len(items):
            raise ValueError(f'Duplicate key in {p}')
        return d
    return json.loads(Path(p).read_text(), object_pairs_hook=pairs)


def write(p, obj):
    tmp = p.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(obj, allow_nan=False, sort_keys=True))
    tmp.replace(p)


def validate(values, allowed, complete=False):
    if not isinstance(values, dict) or not set(values) <= allowed:
        raise ValueError('Unexpected hull competitor IDs')
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in values.values()):
        raise ValueError('Expected finite competitor cell energies in eV')
    if complete and set(values) != allowed:
        raise ValueError(f'Missing {len(allowed-set(values))} required hull energies')


def infer(model, folder, output, ids, hashes, checkpoint):
    from .physics import atoms_from
    for name, expected in hashes.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Hull input changed: {name}')
    pools = read(folder/'systems.json')
    mapping = read(folder/'targets_to_systems.json')
    systems = {mapping[k] for k in ids if k in mapping}
    required = {k for system in systems for k in pools[system]}
    allowed = {k for pool in pools.values() for k in pool}
    dest = output/'hull_energies.json'
    stamp = output/'hull_run.json'
    meta = dict(checkpoint_sha256=checkpoint, input_sha256=hashes)
    if stamp.exists() and read(stamp) != meta:
        raise ValueError('Different hull checkpoint or pool')
    if dest.exists() and not stamp.exists():
        raise ValueError('Cannot resume unverified hull energies')
    write(stamp, meta)
    values = read(dest) if dest.exists() else {}
    validate(values, allowed)
    todo = required - values.keys()
    try:
        with open(folder/'competitors.jsonl','rt') as fp:
            for line in fp:
                if not todo:
                    break
                item = json.loads(line)
                key = item['entry_id']
                if key not in todo:
                    continue
                m = np.asarray(item['magmoms_muB'], dtype=float)
                if m.shape != (len(item['species']),) or not np.isfinite(m).all():
                    raise ValueError(f'Invalid magnetic input for {key}')
                e = float(model.energy(atoms_from(item), m))
                if not math.isfinite(e):
                    raise ValueError(f'Nonfinite energy for {key}')
                values[key] = e
                todo.remove(key)
                if len(values) % 64 == 0:
                    write(dest, values)
                    print('hull', len(values), 'cached, remaining', len(todo), flush=True)
    finally:
        write(dest, values)
    if todo:
        raise ValueError('Missing structures in hull pool')
    print('hull', len(required), 'competitors covered', flush=True)


def fraction(comp, elements):
    return np.array([comp.get(el, 0) for el in elements], float)/sum(comp.values())


class ModelHull:
    def __init__(self, reference, predictions, cfg, corrected=False, system=None, partial=False):
        data = read(reference/'hull_pool.json')
        self.pool = data['competitors']
        self.systems = data['systems']
        self.mapping = data['targets']
        self.corrected = corrected
        self.zero = cfg['zero_tolerance_eV_atom']
        self.cache = {}
        if system is not None and system not in self.systems:
            raise ValueError(f'Unknown chemical system: {system}')
        required = set(self.pool if system is None else self.systems[system])
        path = predictions/'hull_energies.json'
        self.values = read(path) if path.exists() else {}
        validate(self.values, set(self.pool))
        self.missing = len(required - self.values.keys())
        if self.missing and not partial:
            raise ValueError(f'Missing {self.missing} required competitors in {path}. Run the hull stage first.')
        stamp = predictions/'hull_run.json'
        if stamp.exists() and read(stamp)['input_sha256'] != cfg['input_sha256']:
            raise ValueError('Hull pool version mismatch')
        if stamp.exists() and (predictions/'run.json').exists():
            if read(stamp)['checkpoint_sha256'] != read(predictions/'run.json')['checkpoint_sha256']:
                raise ValueError('Stage one and hull use different checkpoints')

    def solve(self, key, target, selected_energy):
        system = self.mapping[key]
        ids = self.systems[system]
        elements = system.split('-')
        if system not in self.cache:
            matrix = np.array([fraction(self.pool[k]['composition'], elements) for k in ids]).T
            cost = np.array([(self.values[k]+(0 if self.corrected else self.pool[k]['correction_eV']))/
                             sum(self.pool[k]['composition'].values()) for k in ids])
            self.cache[system] = matrix, cost
        matrix, cost = self.cache[system]
        b = fraction(target['composition'], elements)
        lp = linprog(cost, A_eq=matrix, b_eq=b, method='highs')
        if not lp.success or np.max(abs(matrix@lp.x-b)) > 1e-7 or abs(lp.x.sum()-1)>1e-7:
            raise RuntimeError(f'No balanced decomposition for {key}')
        energy = (selected_energy+(0 if self.corrected else target['mp2020_correction_eV']))/target['natoms']
        height = energy - lp.fun
        return (0.0 if abs(height)<self.zero else height), dict(
            system=system, selected_energy_eV=selected_energy, model_hull_eV_atom=float(lp.fun),
            competitors=len(ids), decomposition={k:float(w) for k,w in zip(ids,lp.x) if w>1e-9})
