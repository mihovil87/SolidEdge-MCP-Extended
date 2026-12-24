"""ISO Metric hole selection using synthetic catalog rows."""

from unittest.mock import MagicMock

import pytest

from solidedge_mcp.backends.features import _hole_catalog as catalog
from solidedge_mcp.tools.features import _holes as tools


@pytest.mark.parametrize(
    "kind,subtype,size,label,stored,fit,expected",
    [
        ("regular", None, "m6.0", "General Screw Clearance", "M6", "Normal (H13)", {}),
        ("regular", "drill", "6", "Drill Size", "6.000000000000001", "Exact", {}),
        ("regular", "dowel", "6", "Dowel", "\xd86.0", "Press", {}),
        (
            "counterbore",
            None,
            "M6",
            "Socket Head, 4762",
            "M6",
            "Normal (H13)",
            dict(recess_diameter=0.011, counterbore_depth=0.0068),
        ),
        (
            "counterbore",
            "shoulder",
            "M6",
            "Shoulder Screw, 7379",
            "M6 (Thread)",
            "Loose (H14)",
            dict(recess_diameter=0.011, counterbore_depth=0.0068),
        ),
        (
            "countersink",
            None,
            "M6",
            "Socket Flat Head. 10642",
            "M6",
            "Close (H12)",
            dict(recess_diameter=0.011, countersink_angle=90),
        ),
    ],
)
def test_row(kind, subtype, size, label, stored, fit, expected):
    request = catalog.key(
        kind, size, subtype, None if fit.startswith(("Normal", "Exact")) else fit.split()[0].lower()
    )
    row = dict(
        A=label,
        B=stored,
        C=fit,
        D="6.6",
        E="11",
        F="90" if kind == "countersink" else "6.8",
        G="0.8",
    )
    info, diameter, opts = catalog.select(request, [dict(row, C="Other"), row])
    assert info["Standard"] == "ISO Metric"
    assert (info["SubType"], info["Size"], info["Fit"]) == (label, stored, fit)
    assert diameter == pytest.approx(0.0066)
    assert opts == pytest.approx(expected)
    if kind == "countersink":
        assert info["HeadClearance"] == pytest.approx(0.0008)


def test_no_fallback():
    request = catalog.key("regular", "M6", None, None)
    row = dict(A="General Screw Clearance", B="M6", C="Normal (H13)", D="6.6")
    for rows in ([], [row, row], [dict(row, D="inf")], [dict(row, D="0")], [dict(row, B="M60")]):
        with pytest.raises(ValueError):
            catalog.select(request, rows)


@pytest.mark.parametrize(
    "args",
    [
        dict(hole_size="M6"),
        dict(hole_type="regular", hole_fit="close"),
        dict(hole_type="regular", hole_size="M6", diameter=0.006),
        dict(hole_type="regular", hole_size="6", hole_subtype="dowel"),
        dict(hole_type="regular", hole_size="M6x1"),
        dict(hole_type="regular", hole_size="M6", hole_fit="press"),
        dict(hole_type="tapped", hole_size="M6"),
        dict(hole_type="counterbore", hole_size="M6", thread_size="M6"),
        dict(hole_type="counterbore", hole_size="M6", counterbore_depth=0.005),
        dict(hole_type="countersink", hole_size="M6", hole_subtype="hex"),
    ],
)
def test_invalid_before_com(monkeypatch, args):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    assert "error" in tools.create_hole(**args)
    assert not manager.mock_calls
