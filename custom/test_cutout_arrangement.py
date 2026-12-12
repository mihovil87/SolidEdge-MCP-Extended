import math
from unittest.mock import Mock
import pytest
from pydantic import TypeAdapter, ValidationError
from arrangement_plan import (
    Arrangement,
    Linear,
    Rectangular,
    Circular,
    compile_arrangement,
    scaled,
)
import cutout_arrangement as tool

LINE = Linear(kind="linear", axis="x", count=4, pitch=0.01)


def plan(layout=LINE, prefix="Mount", diameter=0.004):
    return compile_arrangement(
        layout, prefix, diameter, "finite", "Reverse", 0.012, 0.006
    )[1]


@pytest.mark.parametrize("axis", ["x", "y"])
def test_line(axis):
    p = plan(LINE.model_copy(update={"axis": axis}))
    assert [pt[axis == "y"] for pt in p["centers_m"]] == pytest.approx(
        [-0.015, -0.005, 0.005, 0.015]
    )
    assert p["links"]["Mount" + axis.upper() + "1"] == "MountPitch * 3 / 2"
    assert p["links"]["MountD4"] == "MountDiameter"
    assert p["planned_removed_mm3"] == pytest.approx(96 * math.pi)


def test_grid():
    p = plan(
        Rectangular(kind="rectangular", columns=3, rows=2, pitch_x=0.02, pitch_y=0.01)
    )
    assert p["centers_m"][1] == (0, -0.005)
    assert "MountX2" not in p["links"]
    assert p["links"]["MountY6"] == "MountPitchY / 2"
    assert p["links"]["MountX3"] == "MountPitchX"


@pytest.mark.parametrize("n", range(3, 33))
def test_ring(n):
    p = plan(Circular(kind="circular", count=n, radius=0.04, start_angle_deg=90))
    pts = p["centers_m"]
    assert pts[0] == (0, 0.04)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        assert math.dist(a, b) == pytest.approx(0.08 * math.sin(math.pi / n))
        assert math.hypot(*a) == pytest.approx(0.04)
    for target, formula in p["links"].items():
        parts = formula.split()
        length = p["values_m"][parts[0]]
        for op, k in zip(parts[1::2], parts[2::2]):
            length = length * int(k) if op == "*" else length / int(k)
        assert length == pytest.approx(p["values_m"][target], abs=1e-10)


@pytest.mark.parametrize(
    "fields",
    [
        {"count": True},
        {"count": 33},
        {"axis": "z"},
        {"pitch": 0},
        {"pitch": float("inf")},
        {"pitch": "1"},
        {"other": 0},
    ],
)
def test_invalid(fields):
    with pytest.raises(ValidationError):
        TypeAdapter(Arrangement).validate_python(LINE.model_dump() | fields)


def test_refusals():
    with pytest.raises(ValueError):
        plan(prefix="A + B")
    with pytest.raises(ValueError):
        plan(diameter=0.010)
    with pytest.raises(ValueError):
        plan(
            Rectangular(
                kind="rectangular", columns=6, rows=6, pitch_x=0.01, pitch_y=0.01
            )
        )
    with pytest.raises(ValueError):
        scaled("A", 1e-8, 0.02)


@pytest.fixture
def env(monkeypatch):
    doc = Mock()
    doc.Models.Count = 1
    model = doc.Models.Item.return_value
    model.Body.Volume = 0.001
    cut = Mock(
        return_value={
            "status": "verified",
            "feature_name": "Cut1",
            "cutout_index": 1,
            "volume_mm3": 1e6,
        }
    )
    monkeypatch.setattr(tool, "live_target", lambda token: doc)
    monkeypatch.setattr(tool, "plane_index", lambda *_: 1)
    monkeypatch.setattr(tool, "se_create_multi_profile_cutout", cut)
    monkeypatch.setattr(tool.query_manager, "_find_variable", lambda *_: None)
    monkeypatch.setattr(
        tool.query_manager, "get_variables", Mock(return_value={"variables": []})
    )
    monkeypatch.setattr(tool.sketch_manager, "accumulated_profiles", [])
    return doc, cut


def run(action="preview"):
    return tool.se_create_cutout_arrangement(
        "token", LINE, "Mount", 0.004, "through_all", "Normal", 0.012, action=action
    )


def test_no_write(env):
    doc, cut = env
    assert run()["status"] == "preview"
    tool.query_manager.get_variables.return_value = {
        "variables": [{"name": "mountpitch"}]
    }
    with pytest.raises(ValueError):
        run("create")
    cut.assert_not_called()
    doc.Variables.Add.assert_not_called()


def test_stop(env):
    doc, cut = env
    cut.return_value = {"error": "failed cut", "recovery_required": True}
    assert run("create") == cut.return_value
    doc.Variables.Add.assert_not_called()
    cut.assert_called_once()


def test_partial(env):
    doc, cut = env
    doc.Variables.Add.side_effect = RuntimeError("busy")
    result = run("create")
    assert result["recovery_required"] and result["stage"] == "masters"
    doc.Variables.Add.assert_called_once_with("MountPitch", "10 mm")
    doc.Variables.Edit.assert_not_called()
    cut.assert_called_once()
