"""Read the installed metric standard thread table without starting Excel."""

import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

STANDARD = "ISO Metric"
SUBTYPE = "Standard Thread"


STANDARDS = (
    "ISO Metric",
    "ANSI Metric",
    "DIN Metric",
    "GB Metric",
    "GOST Metric",
    "JIS Metric",
    "UNI Metric",
)


def installed_book(app, standard=STANDARD):
    if standard not in STANDARDS:
        raise ValueError("Unsupported metric thread standard.")
    import win32api
    import win32process

    pid = win32process.GetWindowThreadProcessId(app.hWnd)[1]
    handle = win32api.OpenProcess(0x410, False, pid)
    try:
        exe = Path(win32process.GetModuleFileNameEx(handle, 0))
    finally:
        handle.Close()
    if exe.name.lower() != "edge.exe":
        raise ValueError("Cannot identify the Solid Edge installation.")
    return exe.parent.parent / "Preferences" / "Holes" / (standard + ".xlsx")


def read_table(path, number, name, columns, titles):
    # Fail closed on changes to the SE2021 workbook layout.
    with ZipFile(path) as book:

        def xml(part):
            entry = book.getinfo("xl/" + part + ".xml")
            if entry.file_size > 8_000_000:
                raise ValueError("Unexpected catalog size.")
            return ET.fromstring(book.read(entry))

        sheets = [s.get("name") for s in xml("workbook").find("{*}sheets")]
        if sheets[1] != "Units" or sheets[number - 1] != name:
            raise ValueError("Unexpected metric catalog sheets.")
        strings = ["".join(s.itertext()) for s in xml("sharedStrings")]

        def cells(row):
            result = {}
            for c in row:
                v = c.findtext("{*}v")
                if v is not None:
                    result[c.get("r").rstrip("0123456789")] = (
                        strings[int(v)] if c.get("t") == "s" else v
                    )
            return result

        units = xml("worksheets/sheet2").find("{*}sheetData")[0]
        if cells(units).get("A") != "mm":
            raise ValueError("Expected millimetre catalog.")
        table = xml(f"worksheets/sheet{number}").find("{*}sheetData")
        headings = cells(table[0])
        if [headings.get(k) for k in columns] != titles:
            raise ValueError(f"Unexpected {name} table columns.")
        for row in table[1:]:
            yield cells(row)


def rows(path):
    titles = [
        "Size",
        "Nominal Diameter",
        "Tap Drill Diameter",
        "Internal Minor",
        "External Minor",
        "Pitch",
    ]
    for item in read_table(path, 4, "Threaded", "DEFGHV", titles):
        if item.get("A") == "1" and item.get("B") == SUBTYPE and item.get("C", "").startswith("M"):
            yield item


def select(size, table, standard=STANDARD):
    if standard not in STANDARDS:
        raise ValueError("Unsupported metric thread standard.")
    size = re.sub(r"^M\.", "M0.", size.strip(), flags=re.I)
    match = re.fullmatch(
        r"M(\d{1,3}(?:\.\d{1,5})?)(?:\s*[x×]\s*(\d{1,3}(?:\.\d{1,5})?))?", size, re.I
    )
    if not match:
        raise ValueError("Use a metric M size such as M6 or M6x0.75.")
    nominal, pitch = match.groups()
    matches = [
        row
        for row in table
        if float(row["E"]) == float(nominal)
        and (row["C"] == "M" if pitch is None else float(row.get("V", 0)) == float(pitch))
    ]
    if len(matches) != 1:
        raise ValueError("Thread size is absent or ambiguous in the installed metric catalog.")
    row = matches[0]
    major, drill, minor, external, lead = (float(row[k]) / 1000 for k in "EFGHV")
    if not (
        math.isfinite(major)
        and 0 < minor < major
        and 0 < drill < major
        and 0 < external < major
        and 0 < lead < major
    ):
        raise ValueError("Invalid thread dimensions in catalog.")
    return dict(
        Standard=standard,
        Units=1,
        ThreadSetting=164,
        SubType=SUBTYPE,
        Size=row["D"],
        ThreadDescription=row["D"],
        ThreadNominalDiameter=major,
        ThreadMinorDiameter=minor,
        ThreadExternalDiameter=external,
        ThreadTapDrillDiameter=drill,
    ), lead
