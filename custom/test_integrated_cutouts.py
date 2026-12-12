"""Cross-stage regression cases for the linked plate and disc, without CAD."""

import math
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from arrangement_plan import Circular, Rectangular, compile_arrangement
from dimension_link import plan_link
from polygon_plan import Driver, compile_polygon
from parametric_circle import plan_circle


def verify_sources(plan, stock, expressions):
    rows = {
        n: SimpleNamespace(
            DisplayName=n, Value=v, UnitsType=1, Formula=plan["links"].get(n, "")
        )
        for n, v in (stock | plan["values_m"]).items()
    }
    table = Mock()
    table.Item.side_effect = rows.__getitem__
    table.Count = 0
    for target, formula in expressions.items():
        value = rows[target].Value
        rows[target].Formula = plan_link(table, target, formula, value)["formula"]
    # Reversing the dependency through an offset must be rejected.
    with pytest.raises(ValueError, match="Circular"):
        plan_link(
            table,
            "StockSize",
            "MountX1 * " + ("3" if "MountRadius" in rows else "4"),
            stock["StockSize"],
        )


@pytest.mark.parametrize(
    "w,h,d,t",
    [
        (60, 60, 4, 12),
        (66, 60, 4, 12),
        (60, 66, 4, 12),
        (60, 60, 5, 12),
        (60, 60, 4, 14),
        (66, 66, 5, 14),
    ],
)
def test_linked_plate(w, h, d, t):
    vertices = [
        (x / 1000, y / 1000)
        for x, y in [
            (-30, -30),
            (w - 30, -30),
            (w - 30, h - 30),
            (-20, h - 30),
            (-20, h - 40),
            (-30, h - 40),
        ]
    ]
    drivers = [
        Driver(edge=i, axis=a, name=n)
        for i, a, n in [
            (1, "x", "StockSize"),
            (2, "y", "PlateHeight"),
            (4, "y", "NotchHeight"),
            (5, "x", "NotchWidth"),
        ]
    ]
    _, spans, area = compile_polygon(vertices, drivers)
    stock = {s.name: s.length for s in spans if s.name}
    stock["BodyDepth"] = t / 1000
    layout = Rectangular(
        kind="rectangular", columns=2, rows=2, pitch_x=w / 2000, pitch_y=h / 2000
    )
    _, p = compile_arrangement(
        layout, "Mount", d / 1000, "finite", "Reverse", t / 1000, t / 2000
    )
    verify_sources(
        p,
        stock,
        dict(
            MountPitchX="StockSize / 2",
            MountPitchY="PlateHeight / 2",
            MountDepth="BodyDepth / 2",
        ),
    )
    assert area * 1e6 * t - p["planned_removed_mm3"] == pytest.approx(
        (w * h - 100) * t - math.pi * d * d * t / 2
    )
    assert set(p["centers_m"]) == {
        (i * w / 4000, j * h / 4000) for i in (-1, 1) for j in (-1, 1)
    }


@pytest.mark.parametrize(
    "size,d,t", [(60, 4, 12), (66, 4, 12), (60, 5, 12), (60, 4, 14), (66, 5, 14)]
)
def test_linked_disc(size, d, t):
    _, stock = plan_circle(0, 0, size / 1000, "StockSize", None, None)
    layout = Circular(kind="circular", count=6, radius=size / 3000)
    _, p = compile_arrangement(
        layout, "Mount", d / 1000, "through_all", "Reverse", t / 1000, None
    )
    verify_sources(p, stock, dict(MountRadius="StockSize / 3"))
    assert p["planned_removed_mm3"] == pytest.approx(6 * math.pi * (d / 2) ** 2 * t)
    for x, y in p["centers_m"]:
        assert math.hypot(x, y) * 1000 == pytest.approx(size / 3)
        assert math.hypot(x, y) * 1000 + d / 2 < size / 2
