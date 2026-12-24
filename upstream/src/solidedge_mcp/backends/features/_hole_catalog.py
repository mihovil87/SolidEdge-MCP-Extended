"""Resolve non-threaded ISO Metric holes from the active SE installation."""

import math
import re

from ._thread_catalog import STANDARD, read_table

TABLES = {
    "regular": (3, "Simple", []),
    "counterbore": (5, "Counterbore", ["Counterbore Diameter", "Counterbore Depth"]),
    "countersink": (
        6,
        "Countersink",
        ["Countersink Diameter", "Countersink Angle", "Countersink Head Clearance"],
    ),
}
SUBTYPES = {
    "regular": {"clearance": "General Screw Clearance", "drill": "Drill Size", "dowel": "Dowel"},
    "counterbore": {
        "socket": "Socket Head, 4762",
        "hex": "Hex Head, 4016, 4017, 4018",
        "cheese": "Cheese Head, 1207",
        "pan": "Pan Head, 7045",
        "shoulder": "Shoulder Screw, 7379",
    },
    "countersink": {"socket_flat": "Socket Flat Head. 10642"},
}
FITS = {"close": "Close (H12)", "normal": "Normal (H13)", "loose": "Loose (H14)"}


def rows(path, kind):
    number, name, extra = TABLES[kind]
    titles = ["Sub Type", "Size", "Fit", "Hole Diameter", *extra]
    return read_table(path, number, name, "ABCDEFG"[: len(titles)], titles)


def key(kind, size, subtype, fit):
    if kind not in SUBTYPES:
        raise ValueError("hole_size requires regular, counterbore or countersink.")
    choices = SUBTYPES[kind]
    if subtype is None:
        subtype = next(iter(choices))
    if subtype not in choices:
        raise ValueError(f"Use one of {list(choices)} for {kind}.")
    numeric = subtype in ("drill", "dowel")
    pattern = r"([0-9]{1,3}(?:[.][0-9]{1,5})?)"
    match = re.fullmatch(pattern if numeric else "M" + pattern, size.strip(), re.I)
    if not match or float(match[1]) <= 0:
        raise ValueError("Use a positive mm size like 6." if numeric else "Use an M size like M6.")
    if subtype == "dowel":
        if fit not in ("nominal", "clearance", "press", "transitional"):
            raise ValueError("Select nominal, clearance, press or transitional for a dowel.")
        label = fit.title()
    elif subtype == "drill":
        if fit not in (None, "exact"):
            raise ValueError("Drill sizes require exact fit.")
        label = "Exact"
    else:
        label = FITS.get("normal" if fit is None else fit)
        if not label:
            raise ValueError("Choose normal, close or loose fit.")
    return subtype, choices[subtype], float(match[1]), label


def select(request, table):
    subtype, name, size, fit = request
    matches = []
    for row in table:
        if row.get("A") != name or row.get("C") != fit:
            continue
        raw = row["B"]
        if subtype == "dowel":
            raw = raw.lstrip("\u00d8\u00f8\u2300")
        elif subtype != "drill":
            if not raw.startswith("M"):
                continue
            raw = raw[1:].removesuffix(" (Thread)")
        if math.isclose(float(raw), size, rel_tol=1e-12):
            matches.append(row)
    if len(matches) != 1:
        raise ValueError(f"Absent or ambiguous ISO Metric row for {name}, {size:g}, {fit}.")
    row = matches[0]

    def metres(column):
        value = float(row[column]) / 1000
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Invalid ISO Metric dimension.")
        return value

    selection = dict(Standard=STANDARD, Units=1, SubType=name, Size=row["B"], Fit=fit)
    options = {}
    if subtype in SUBTYPES["counterbore"]:
        options.update(recess_diameter=metres("E"), counterbore_depth=metres("F"))
    elif subtype == "socket_flat":
        options.update(recess_diameter=metres("E"), countersink_angle=float(row["F"]))
        selection["HeadClearance"] = metres("G")
    return selection, metres("D"), options
