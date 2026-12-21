import copy
import numpy as np
import pytest
from leaderboard.cards import ROOT
from leaderboard.tasks import entries, validate, home, pes_page


def test_current_records():
    models, sets = entries(ROOT)
    assert list(models) == ['prophet-spin', 'mmace-public', 'mmace-fine-tuned']
    for (_, scores), target in zip(models.values(), [(.598,160,29),(.335,118,24),(.321,113,19)]):
        groups = scores['ground_state_breakdown']
        assert (round(scores['total_score'], 3), groups['original']['hits'],
                groups['nonmagnetic']['hits']) == target
    assert 'archive.html' in home(models)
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
    pages = {key: model_page(*entry) for key, entry in models.items()}
    assert all('Awaiting public release' in text for text in pages.values())
    assert 'prophet-spin-v2l.html' in pages['prophet-spin']
    assert 'PSDI v2.0' in pages['mmace-public']
    assert 'PSDI v1.0' in pages['mmace-fine-tuned']
    assert 'PSDI v2.0' not in pages['mmace-fine-tuned']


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
