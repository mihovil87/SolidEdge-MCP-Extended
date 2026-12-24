"""Exercise ISO thread matching without needing Solid Edge or a vendor catalog."""

from unittest.mock import MagicMock

import pytest

from solidedge_mcp.backends.features import _thread_catalog as catalog
from solidedge_mcp.tools.features import _holes as tools

COARSE = dict(C="M", D="M6", E="6", F="5", G="4.917", H="4.773", V="1")
FINE = dict(C="Mx0.75", D="M6 x 0.75", E="6", F="5.25", G="5.188", H="5.08", V="0.75")


@pytest.mark.parametrize("size", ["M6", "m6x1", "M6 x 1.00"])
def test_coarse(size):
    entry, pitch = catalog.select(size, [FINE, COARSE])
    assert entry["Size"] == "M6"
    assert pitch == 0.001
    assert entry["ThreadMinorDiameter"] == pytest.approx(0.004917)


@pytest.mark.parametrize("size", ["M6x0.75", "m6 x 0.75", "M6 × 0.75"])
def test_fine(size):
    entry, pitch = catalog.select(size, [COARSE, FINE])
    assert pitch == 0.00075
    assert entry["ThreadTapDrillDiameter"] == 0.00525
    assert entry["ThreadExternalDiameter"] == 0.00508
    assert entry["ThreadMinorDiameter"] == 0.005188


@pytest.mark.parametrize(
    "size,rows",
    [
        ("M6x0.77", [COARSE, FINE]),
        ("M6", [FINE]),
        ("M6", [COARSE, COARSE]),
        ("M6", [dict(COARSE, G="6")]),
        ("M6", [dict(COARSE, V="0")]),
        ("M6foo", [COARSE]),
        ("M6x", [FINE]),
        ("1/4-20", [COARSE]),
    ],
)
def test_no_fallback(size, rows):
    with pytest.raises(ValueError):
        catalog.select(size, rows)


@pytest.mark.parametrize(
    "extra",
    [
        dict(physical_thread=True),
        dict(hole_type="tapped", physical_thread=True),
        dict(hole_type="regular", thread_size="M6"),
        dict(hole_type="tapped", thread_size="M6", thread_minor_diameter=0.005),
        dict(hole_type="tapped", thread_size="M6", method="through_all"),
    ],
)
def test_incompatible_settings(monkeypatch, extra):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    assert "error" in tools.create_hole(**extra)
    assert not manager.mock_calls


@pytest.mark.parametrize("standard", catalog.STANDARDS)
def test_selected_standard(standard):
    entry, pitch = catalog.select("M6x0.75", [COARSE, FINE], standard)
    assert entry["Standard"] == standard
    assert entry["Units"] == 1
    assert entry["ThreadSetting"] == 164
    assert pitch == 0.00075


@pytest.mark.parametrize("size", ["M.25", "M0.25"])
def test_submillimetre(size):
    row = dict(C="M", D="M.25", E=".25", F=".175", G=".169", H=".159", V=".075")
    assert catalog.select(size, [row])[0]["Size"] == "M.25"


def test_reject_unknown_workbook_before_com():
    with pytest.raises(ValueError):
        catalog.installed_book(None, "../custom")
    with pytest.raises(ValueError):
        catalog.select("M6", [COARSE], "unsupported")


def test_catalog_requires_size(monkeypatch):
    manager = MagicMock()
    monkeypatch.setattr(tools, "feature_manager", manager)
    for kind in (None, "regular", "tapped"):
        assert "error" in tools.create_hole(hole_type=kind, thread_standard="DIN Metric")
    assert not manager.mock_calls
