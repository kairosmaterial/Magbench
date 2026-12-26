import copy
import numpy as np
import pytest
from leaderboard.site import ROOT
from leaderboard.tasks import entries, validate, home, pes_page, task_entries


def test_current_records():
    models, sets = entries(ROOT)
    assert list(models) == ['prophet-spin', 'mmace-public', 'mmace-fine-tuned', 'magpt']
    tasks = task_entries(models)
    assert [k for k, _ in tasks] == ['prophet-spin', 'mmace-public', 'magpt']
    assert 'mmace-fine-tuned' not in home(models)
    assert pes_page(models, sets).count('models/mmace-fine-tuned.html') == 3
    for (_, (_, scores)), target in zip(tasks, [(.600,160,29),(.335,118,24),(.084,22,13)]):
        groups = scores['ground_state_breakdown']
        assert (round(scores['total_score'], 3), groups['original']['hits'],
                groups['nonmagnetic']['hits']) == target
    assert 'models/prophet-spin.html' in home(models)
    assert 'Compositions absent from training' in pes_page(models, sets)
    bad = copy.deepcopy(models['mmace-public'][1])
    bad['ground_state_breakdown']['original']['hits'] += 1
    with pytest.raises(ValueError, match='original'):
        validate(bad)


@pytest.mark.parametrize('head', [False, True])
def test_head_route_is_opt_in(monkeypatch, head):
    from magbench import physics
    from magbench.adapters import ProphetSpinV1
    from types import SimpleNamespace
    model = ProphetSpinV1.__new__(ProphetSpinV1)
    if head:
        model.head_decides_ground = True
    model.moment_predictor = SimpleNamespace(predict_moments=lambda atoms, seed: np.array([.01, 0]))
    model.energy = lambda atoms, moments: 0.
    monkeypatch.setattr(physics, 'magnetic_seeds', lambda n, cfg: [np.array([1, -1])])

    def relax(model, atoms, moments, cfg, report, magnetic_indices, head_seeds):
        np.testing.assert_allclose(moments, [.01, 0] if head else [.1, -.1])
        if head:
            np.testing.assert_equal(head_seeds, [5., -5.])
        else:
            assert head_seeds is None
        return dict(energy_eV=0., relax_steps=0)

    monkeypatch.setattr(physics, 'relax_candidate', relax)
    physics.search_ground_state(model, [1, 2], physics.DEFAULTS)


def test_release_and_checkpoint_disclosures():
    from leaderboard.tasks import model_page
    models, sets = entries(ROOT)
    assert 'pretraining data of the public mMACE checkpoint' in pes_page(models, sets)
    pages = {key: model_page(*entry, models, sets) for key, entry in models.items()}
    assert all('Awaiting public release' in text for text in pages.values())
    assert 'separate moment head' in pages['prophet-spin']
    assert 'PSDI v2.0' in pages['mmace-public']
    assert 'PSDI v1.0' in pages['mmace-fine-tuned']
    tuned = pages['mmace-fine-tuned']
    assert 'href="../pes.html"' in tuned
    assert '<table' not in tuned and 'MagBench-Tasks' not in tuned
    assert 'Ground-state' not in tuned and 'Exchange' not in tuned
    assert 'PSDI v2.0' not in tuned
    assert '402,753 updates (13 epochs)' in tuned


def test_external_replay(tmp_path, capsys):
    from preview240.replay import FILES, replay, verify
    folder = ROOT / 'preview240/entries/prophet-spin'
    for results in [None, tmp_path]:
        replay(folder, tmp_path, results)
        assert 'skipped' in capsys.readouterr().out
    for name in FILES:
        assert not (folder / name).exists()
    sample = tmp_path / 'sample'
    sample.write_bytes(b'abc')
    with pytest.raises(ValueError, match='size'):
        verify(sample, dict(size=2))
    with pytest.raises(ValueError, match='SHA256'):
        verify(sample, dict(size=3, sha256='0'*64))


def test_magpt_denominators():
    from leaderboard.tasks import TASKS, subset_scores, model_page
    models, sets = entries(ROOT)
    card, scores = models['magpt']
    coverage = card['coverage']
    ids = set(coverage['materials'])
    assert len(ids) == 47
    expected = {
        'prophet-spin': .6301387859155628,
        'mmace-public': .2990488153279006,
        'magpt': .4570201931459875,
    }
    for key, (_, result) in task_entries(models):
        means, total = subset_scores(result, ids)
        assert total == pytest.approx(expected[key], abs=1e-12)
        for task, count in zip(TASKS, (47, 31, 24, 24, 18)):
            values = [r['scores'][task] for r in result['materials']
                      if r['id'] in ids and r['scores'][task] is not None]
            assert len(values) == count
            assert means[task] == pytest.approx(sum(values) / count, abs=1e-12)
            if key == 'magpt':
                full = sum(values) / TASKS[task][1]
                assert result['dimensions'][task]['mean_material_score'] == pytest.approx(full, abs=1e-12)
    with pytest.raises(ValueError, match='hull'):
        validate(scores)
    bad = copy.deepcopy(scores)
    next(r for r in bad['materials'] if r['id'] not in ids)['scores']['ground_state'] = 1
    with pytest.raises(ValueError, match='unsupported'):
        validate(bad, coverage)
    counts = [(26, 457, 2644, 371), (8, 83, 4653, 48), (34, 603, 5497, 474)]
    for group, (structures, pairs, full, correct) in zip(sets, counts):
        subset = group['magpt_subset']
        row = group['results']['magpt']
        assert (subset['structures'], subset['pairs'], subset['full_pairs']) == (structures, pairs, full)
        assert subset['axes']['z']['correct'] == correct
        assert row['order_percent'] == 100 * correct / full
        assert row['mae_meV_atom'] is None
    for page in (home(models), pes_page(models, sets)):
        assert '47 of 240' in page and 'scoring zero' in page
        assert 'subset-tasks' not in page
    assert pes_page(models, sets).count('>—</td>') == 3
    page = model_page(card, scores, models, sets)
    for section in ('subset-tasks', 'subset-pes', 'subset-axes'):
        assert section in page


def test_pes_only_replay(tmp_path, capsys):
    from preview240.replay import replay
    folder = ROOT / 'preview240/entries/mmace-fine-tuned'
    assert {p.name for p in folder.iterdir()} == {'card.json'}
    replay(folder, tmp_path, tmp_path)
    assert not capsys.readouterr().out


@pytest.mark.parametrize('key', [k for k, _ in task_entries(entries(ROOT)[0])])
def test_current_replay(key, monkeypatch, capsys):
    import os
    from pathlib import Path
    from preview240.replay import replay
    preview = ROOT / 'preview240'
    results = os.getenv('MAGBENCH_240_RESULTS')
    targets = Path(os.getenv('MAGBENCH_240_TARGETS', preview / 'targets'))
    if not results or not (targets / 'hull_pool.json').exists():
        pytest.skip('External results and prepared targets are required')
    monkeypatch.syspath_prepend(str(preview))
    replay(preview / 'entries' / key, targets, Path(results))
    assert f'{key} {entries(ROOT)[0][key][1]["total_score"]} ' in capsys.readouterr().out
