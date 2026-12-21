"""Small, synthetic fixed-moment sets with known pair counts."""
import json
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from pes.files import digest
from pes.predict import batch, run
from pes.score import evaluate, metrics


def example(dft, model, groups=None, refs=()):
    states, targets, rows = [], [], []
    for i, (a, b) in enumerate(zip(dft, model, strict=True)):
        state = dict(id=str(i), numbers=[26], cell=np.eye(3).tolist(),
                     positions=[[0, 0, 0]], moments=[-2])
        group = 1 if groups is None else groups[i]
        states.append(state)
        targets.append(dict(id=str(i), energy=a / 1000, group=group, structure=group,
                            reference=i in refs, forces=[[0, 0, 0]]))
        result = {"energy": b / 1000} if b is not None else {"unsupported": "No spin support"}
        rows.append(dict(id=str(i), **result))
    return states, targets, rows


@pytest.mark.parametrize("gap,prediction,eligible,hits", [
    (0, 4, 0, 0), (1, 4, 0, 0), (1.0001, 4, 1, 1),
    (2, 0, 1, 0), (2, .01, 1, 0), (-2, -.01, 1, 0),
    (2, .0101, 1, 1), (2, -3, 1, 0), (-2, -3, 1, 1),
])
def test_boundaries(gap, prediction, eligible, hits):
    out = metrics("core", *example([0, gap], [0, prediction]))
    assert (out["eligible"], out["correct"]) == (eligible, hits)
    assert out["order_percent"] == (100 * hits if eligible else None)
    assert out["mae_meV_atom"] == pytest.approx(abs(gap - prediction))


@pytest.mark.parametrize("name", ["core", "third"])
def test_all_pairs_and_group_boundaries(name):
    out = metrics(name, *example([0, 2, 5, 90, 99], [0, 3, 8, 0, None], [1, 1, 1, 2, None]))
    assert (out["groups"], out["multi_state_groups"], out["eligible"]) == (2, 1, 3)
    assert out["correct"] == out["differences"] == out["pairs"] == 3
    assert out["mae_meV_atom"] == 2
    assert "energy_mae_meV_atom" not in out


def test_fixed_reference_only_for_differences():
    out = metrics("independent", *example([0, 2, 5], [0, 3, 8], refs=[1]))
    assert out["correct"] == out["eligible"] == out["pairs"] == 3
    assert out["differences"] == 2
    assert out["mae_meV_atom"] == 1.5
    for refs in [[], [0, 2]]:
        with pytest.raises(ValueError, match="one fixed reference"):
            metrics("independent", *example([0, 2, 5], [0, 3, 8], refs=refs))


def test_unsupported_and_common_coverage():
    states, targets, rows = example([0, 2, 5, 7, 9], [0, None, 5, 10, 11], [1, 1, 1, 2, 2])
    full = metrics("third", states, targets, rows)
    assert full["order_percent"] == 50
    assert full["mae_meV_atom"] is None
    assert full["differences"] == full["eligible"] == 4
    assert full["unsupported"] == 1
    other = [dict(id=str(i), energy=i) for i in range(5)]
    for data in [rows, other]:
        sub = metrics("third", states, targets, data, rows)
        assert (sub["structures"], sub["states"], sub["eligible"]) == (1, 2, 1)
        assert sub["order_percent"] == 100


def test_energy_per_atom_and_force_components():
    states, targets, rows = example([2, 6], [4, 12])
    states[1]["numbers"] *= 2
    targets[1]["forces"] *= 2
    rows[0]["forces"] = [[.009, 0, 0]]
    rows[1]["forces"] = [[0, 0, 0]] * 2
    out = metrics("core", states, targets, rows)
    assert out["energy_mae_meV_atom"] == 2.5
    assert out["force_mae_meV_A"] == 1
    assert out["eligible"] == 0
    assert out["mae_meV_atom"] == 1


def test_predict_resume_and_replay(tmp_path, monkeypatch):
    states, targets, _ = example([0, 2], [0, 2])
    manifest = {}
    for part, values in [("inputs", states), ("targets", targets)]:
        key = f"{part}/core.jsonl"
        path = tmp_path / key
        path.parent.mkdir()
        path.write_text("".join(json.dumps(r) + "\n" for r in values))
        manifest[key] = dict(sha256=digest(path), bytes=path.stat().st_size, rows=len(values))
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    checkpoint = tmp_path / "weights"
    checkpoint.write_bytes(b"one")
    args = SimpleNamespace(data=tmp_path, output=tmp_path / "result", resume=False,
                           adapter="fixture_model:create", device="cpu", axis="z",
                           checkpoint=checkpoint, batch_size=2, efs=False)
    calls = []

    def infer(adapter, items, axis, efs):
        calls.append(len(items))
        assert all("energy" not in s and "group" not in s for s in items)
        return [dict(id=s["id"], energy=int(s["id"]) * .002) for s in items]

    monkeypatch.setitem(sys.modules, "fixture_model", SimpleNamespace(create=lambda *a, **k: None))
    monkeypatch.setattr("pes.predict.batch", infer)
    run(args, ["core"])
    path = args.output / "core.jsonl"
    complete = path.read_text()
    header, first, last = complete.splitlines()
    assert json.loads(header)["checkpoint_sha256"] == digest(checkpoint)
    for lines in ([header, first], [header, first, first], [header, last, first],
                  [header, first, '{"id":"1","unsupported":""}'],
                  [header, first, '{"id":"1","energy":NaN}']):
        path.write_text("\n".join(lines) + "\n")
        with pytest.raises(ValueError):
            evaluate(tmp_path, "core", args.output)
    path.write_text(header + "\n" + first + "\n" + last[:5])
    args.resume = True
    run(args, ["core"])
    assert calls == [2, 1] and path.read_text() == complete
    assert evaluate(tmp_path, "core", args.output)["order_percent"] == 100
    checkpoint.write_bytes(b"two")
    with pytest.raises(ValueError, match="metadata"):
        run(args, ["core"])
    (tmp_path / "inputs/core.jsonl").write_text("")
    with pytest.raises(ValueError, match="Data mismatch"):
        evaluate(tmp_path, "core", args.output)


@pytest.mark.parametrize("axis", "xyz")
def test_vector_batch_and_coverage(axis):
    pytest.importorskip("ase")
    states, _, _ = example([1, 2, 3], [1, 2, 3])
    states[1]["numbers"] = [1]
    states[2]["moments"] = [3]

    def infer(items, efs):
        assert efs and len(items) == 1
        assert np.array_equal(items[0][1][0], -2 * np.eye(3)["xyz".index(axis)])
        return [dict(energy=1., forces=[[0, 0, 0]], stress=np.zeros(6))]

    adapter = SimpleNamespace(vector_moments=True, elements={26}, predict_batch=infer,
                              unsupported_reason=lambda a, m: "Moment limit" if m.sum() > 2 else None)
    first, second, third = batch(adapter, states, axis, True)
    assert first["stress"] == np.zeros((3, 3)).tolist()
    assert "atomic numbers" in second["unsupported"]
    assert third["unsupported"] == "Moment limit"
    scalar = SimpleNamespace(energy=lambda a, m: m[0])
    assert batch(scalar, states[:1], axis, False)[0]["energy"] == -2


def test_incompatible_runtime_rejected_before_loading(monkeypatch):
    from pes.predict import prophet
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setitem(sys.modules, "prophet_spin", SimpleNamespace(adapter=SimpleNamespace()))
    with pytest.raises(ImportError, match="strict weight loading"):
        prophet("unused", "cpu")


def test_missing_reference_energy_does_not_remove_order_pairs():
    states, targets, rows = example([0, 2, 5], [0, None, 8], refs=[1])
    out = metrics("independent", states, targets, rows)
    assert out["differences"] == 2 and out["mae_meV_atom"] is None
    assert out["eligible"] == 3 and out["correct"] == 1
