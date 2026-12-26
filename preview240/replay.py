"""Check score records against external predictions, without model inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FILES = ('predictions.json', 'hull_energies.json', 'phonons.jsonl')


def verify(path, record):
    if path.stat().st_size != record['size']:
        raise ValueError(f'Unexpected size for {path}')
    if hashlib.sha256(path.read_bytes()).hexdigest() != record['sha256']:
        raise ValueError(f'Unexpected SHA256 for {path}')


def replay(folder, targets, results):
    if json.loads((folder / 'card.json').read_bytes()).get('pes_only') is True:
        return
    manifest = json.loads((folder / 'sha256.json').read_bytes())
    verify(folder / 'scores.json', manifest['scores.json'])
    if results is None:
        print(f'{folder.name}: skipped, set --results or MAGBENCH_240_RESULTS for external predictions')
        return
    source = results / folder.name
    missing = [name for name in FILES if not (source / name).is_file()]
    if missing:
        print(f"{folder.name}: skipped, missing in {source}: {', '.join(missing)}")
        return
    for name in FILES:
        verify(source / name, manifest[name])

    import numpy as np
    from runner.scoring import evaluate

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / 'phonons').mkdir()
        (work / 'hull_energies.json').write_bytes((source / 'hull_energies.json').read_bytes())
        predictions = json.loads((source / 'predictions.json').read_bytes())
        expected = {p['phonon_file'] for p in predictions.values() if 'phonon_file' in p}
        with (source / 'phonons.jsonl').open() as stream:
            for line in stream:
                item = json.loads(line)
                if not re.fullmatch('[0-9]{3}', item['id']):
                    raise ValueError('Invalid material ID')
                path = f"phonons/{item['id']}.npz"
                expected.remove(path)
                np.savez(work / path, **item['arrays'])
        if expected:
            raise ValueError('Missing spectra')
        partial = folder.name == 'magpt'
        if partial:
            coverage = json.loads((folder / 'card.json').read_bytes())['coverage']
            supported = set(coverage['materials'])
            pool = json.loads((targets / 'hull_pool.json').read_bytes())
            systems = {pool['targets'][k] for k in supported if k in pool['targets']}
            required = {k for system in systems for k in pool['systems'][system]}
            if not predictions.keys() <= supported:
                raise ValueError('Predictions outside MagPT coverage')
            if len(required) != coverage['competitors'] or required != json.loads(
                    (work / FILES[1]).read_bytes()).keys():
                raise ValueError('Incomplete MagPT hull coverage')
        result = evaluate(targets, predictions, work, partial=partial)
        raw = (json.dumps(result, indent=2, allow_nan=False) + '\n').encode()
        if raw != (folder / 'scores.json').read_bytes():
            raise ValueError(f'{folder.name}: score bytes differ')
        print(folder.name, result['total_score'], hashlib.sha256(raw).hexdigest(), flush=True)


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--targets', type=Path, default=ROOT / 'targets')
    parser.add_argument('--results', type=Path, default=os.getenv('MAGBENCH_240_RESULTS') or None,
                        help='Directory of external predictions grouped by entry')
    args = parser.parse_args()
    for folder in sorted((ROOT / 'entries').iterdir()):
        if folder.is_dir():
            replay(folder, args.targets, args.results)
