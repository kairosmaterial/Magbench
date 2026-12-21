"""Exercise the bundled Tasks loader without starting model inference."""
import importlib.util
import io
from pathlib import Path

import pytest


def test_vendor_requires_exact_checkpoint(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    source = Path(__file__).resolve().parents[1] / "benchmark_runner/vendor/prophet_spin/adapter.py"
    spec = importlib.util.spec_from_file_location("vendor_adapter", source)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    monkeypatch.setattr(adapter, "ProphetSpin", lambda _: torch.nn.Linear(2, 1))

    def load(weights):
        payload = io.BytesIO()
        torch.save(weights, payload)
        path = tmp_path / "checkpoint.pt"
        path.write_bytes(b"{}\n" + payload.getvalue())
        return adapter.load_spin_model(path)[0]

    state = torch.nn.Linear(2, 1).state_dict()
    model = load(state)
    assert not model.training
    for key, value in model.state_dict().items():
        assert torch.equal(value, state[key])

    for bad, names in [
        ({"model.heisenberg_density.r_centers": torch.ones(1)},
         ["weight", "bias", "model.heisenberg_density.r_centers"]),
        ({**state, "layer.tp.extra": torch.ones(1)}, ["layer.tp.extra"]),
        ({**state, "weight": torch.ones(1, 3)}, ["weight"]),
        ({**state, "bias": state["bias"].double()}, ["bias"]),
    ]:
        with pytest.raises(ValueError, match="needs the matching runtime") as exc:
            load(bad)
        assert all(key in str(exc.value) for key in names)
