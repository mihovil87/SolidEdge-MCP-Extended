import struct

from solidedge_mcp.backends.export._stl_units import verify_stl_units


def test_stl_units_detects_inches_and_preserves_binary_export(tmp_path):
    path = tmp_path / "mesh.stl"
    record = (0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 2, 0, 0)
    content = bytes(80) + struct.pack("<I12fH", 1, *record)
    path.write_bytes(content)
    assert verify_stl_units(str(path), ((0, 0, 0), (0.0254, 0.0508, 0))) == {
        "units": "inch"
    }
    assert path.read_bytes() == content


def test_unreadable_or_unmatched_mesh_reports_unverified(tmp_path):
    path = tmp_path / "mesh.stl"
    box = ((0, 0, 0), (0.1, 0.2, 0.3))
    assert verify_stl_units(str(path), box)["units"] == "unverified"
    path.write_bytes(b"solid x\nvertex 0 0 0\nvertex nan 10 5\nendsolid\n")
    assert verify_stl_units(str(path), box)["units"] == "unverified"
