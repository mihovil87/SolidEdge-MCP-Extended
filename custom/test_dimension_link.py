"""No native session required."""

from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import dimension_link as link


@pytest.fixture
def model(monkeypatch):
    values = {
        n: SimpleNamespace(DisplayName=n, Value=v, UnitsType=1, Formula="")
        for n, v in dict(
            Pitch=0.01, Wall=0.005, Span=0.02, Depth=0.01, Half=0.005
        ).items()
    }
    table = Mock()
    table.Item.side_effect = values.__getitem__
    table.Count = 0
    table.Edit.side_effect = lambda n, f: setattr(
        values[n], "Formula", f.replace(" ", "")
    )
    doc = SimpleNamespace(Variables=table)
    monkeypatch.setattr(link, "live_target", Mock(return_value=doc))
    return values, table


@pytest.mark.parametrize(
    "formula", ["Pitch", "Wall+Half", "Span - Pitch", "Wall * 2", "Span / 2"]
)
def test_preview_apply(model, formula):
    values, table = model
    plan = link.se_link_dimension("id", "Depth", formula, 0.01)
    assert plan["status"] == "preview" and plan["value_m"] == 0.01
    table.Edit.assert_not_called()
    report = link.se_link_dimension("id", "Depth", formula, 0.01, "apply")
    assert report["status"] == "linked"
    assert report["stored_formula"] == formula.replace(" ", "")
    table.Edit.assert_called_once_with("Depth", plan["formula"])
    with pytest.raises(ValueError, match="already"):
        link.se_link_dimension("id", "Depth", formula, 0.01, "apply")
    assert table.Edit.call_count == 1


def test_chain(model):
    v, _ = model
    v["Pitch"].Formula = "Wall + Half"
    v["Half"].Formula = "Span/4"
    report = link.se_link_dimension("id", "Depth", "Pitch", 0.01, "apply")
    assert set(report["sources"]) == {"Pitch", "Wall", "Half", "Span"}


@pytest.mark.parametrize(
    "bad",
    [
        "Depth",
        "depth",
        "Other",
        "Pitch + Depth",
        "Pitch * 0",
        "Pitch / 0",
        "Pitch * -1",
        "Pitch * 2.0",
        "Pitch / 1000000",
        "Pitch + 1",
        "1 mm",
        "=Pitch",
        "Pitch\n",
        "Pitch + Wall",
        "Span * Wall",
        "Pitch / Half",
        "_foo()",
        "Pitch;run",
        "Pitch + Wall - Half",
        "Wall - Pitch",
        "Pitch - Pitch",
        "Pitch * 2",
        "Pitch.value",
        "[Pitch]",
        "",
    ],
)
def test_refuse_without_write(model, bad):
    with pytest.raises(ValueError):
        link.se_link_dimension("id", "Depth", bad, 0.01, "apply")
    model[1].Edit.assert_not_called()


@pytest.mark.parametrize(
    "fault",
    [
        "angle",
        "name",
        "cycle",
        "cross",
        "stale",
        "unsafe",
        "nan",
        "zero",
        "missing",
        "occupied",
        "token",
        "newsource",
        "expected",
    ],
)
def test_guard(model, fault):
    v, table = model
    if fault == "angle":
        v["Pitch"].UnitsType = 2
    if fault == "name":
        v["Pitch"].DisplayName = "wrong"
    if fault == "cycle":
        v["Pitch"].Formula = "Half * 2"
        v["Half"].Formula = "Pitch / 2"
    if fault == "cross":
        v["Pitch"].Formula = "Depth"
    if fault == "stale":
        v["Pitch"].Formula = "Wall"
    if fault == "unsafe":
        v["Pitch"].Formula = "opaque()"
    if fault == "nan":
        v["Pitch"].Value = float("nan")
    if fault == "zero":
        v["Pitch"].Value = 0
    if fault == "missing":
        v["Pitch"].Formula = None
    if fault == "occupied":
        v["Depth"].Formula = "Another"
    if fault == "token":
        link.live_target.side_effect = ValueError("token")
    if fault == "newsource":
        doc = link.live_target.return_value

        def change(token):
            if link.live_target.call_count == 2:
                v["Pitch"].Formula = "Span/2"
            return doc

        link.live_target.side_effect = change
    with pytest.raises(ValueError):
        link.se_link_dimension(
            "id", "Depth", "Pitch", 0.011 if fault == "expected" else 0.01, "apply"
        )
    table.Edit.assert_not_called()


@pytest.mark.parametrize(
    "fault", ["error", "ignored", "wrong", "drift", "source", "switch"]
)
def test_stop_after_write(model, fault):
    v, table = model

    def edit(n, f):
        if fault == "error":
            raise RuntimeError("native failure")
        if fault == "ignored":
            return
        v[n].Formula = "Span/2" if fault == "wrong" else f
        if fault == "drift":
            v[n].Value = 0.009
        if fault == "source":
            v["Pitch"].Value = 0.008
        if fault == "switch":
            link.live_target.side_effect = ValueError("switched")

    table.Edit.side_effect = edit
    result = link.se_link_dimension("id", "Depth", "Pitch", 0.01, "apply")
    assert result["recovery_required"] and "error" in result
    table.Edit.assert_called_once()
