"""Additions for Tyler Wagler's MIT-licensed SolidEdge-MCP, revision
49384d030c087c643ca3332eb2134bffe393e84c (github.com/tylerwagler/SolidEdge-MCP).
Run with that revision on the Python import path.
"""
import math
from pathlib import Path
from uuid import uuid4

import pythoncom
from pydantic import BaseModel, Field
from win32com.client import VARIANT, gencache
from solidedge_mcp.managers import connection
from solidedge_mcp.server import mcp, startup_server
from solidedge_mcp.tools._registry import register_tool
from solidedge_mcp.backends.constants import GNTTypePropertyConstants as Geometry

_target = None
_token = None


class EdgeSelection(BaseModel):
    face_index: int = Field(ge=0, strict=True)
    edge_index: int = Field(ge=0, strict=True)
    endpoints: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None


def live():
    return connection.get_application().ActiveDocument


def identity(obj):
    return obj._oleobj_.QueryInterface(pythoncom.IID_IUnknown)


def se_identify_active_document() -> dict:
    """Inspect the live foreground document and issue a session-local target token."""
    global _target, _token
    doc = live()
    key = identity(doc)
    result = dict(name=doc.Name, path=doc.FullName, type=int(doc.Type),
                  modified=bool(doc.Dirty), read_only=bool(doc.ReadOnly))
    if key != _target:
        _target, _token = key, uuid4().hex
    return dict(result, target_token=_token)


def writable(token):
    doc = live()
    if not token or token != _token or identity(doc) != _target:
        raise ValueError("The live document differs from the identified target")
    if doc.ReadOnly or doc.Type != 1 or doc.ModelingMode != 2:
        raise ValueError("A writable Ordered part is required")
    return doc


def apply_edges(kind, token, edges, size):
    stage = "rejected"
    try:
        doc = writable(token)
        if not edges or not math.isfinite(size) or size <= 0 or doc.Models.Count != 1:
            raise ValueError("Select edges of a single model and specify a positive finite size")
        model = doc.Models.Item(1)
        faces = model.Body.Faces(1)
        selected, keys = [], []
        for spec in edges:
            if spec.face_index >= faces.Count:
                raise ValueError("Face index out of bounds")
            items = faces.Item(spec.face_index + 1).Edges
            if spec.edge_index >= items.Count:
                raise ValueError("Edge index out of bounds")
            edge = items.Item(spec.edge_index + 1)
            key = identity(edge)
            if key in keys:
                raise ValueError("Duplicate physical edge")
            if spec.endpoints:
                points = [gencache.EnsureDispatch(v).GetPointData((0., 0., 0.))
                          for v in (edge.StartVertex, edge.EndVertex)]
                if not any(all(math.dist(a, b) <= 1e-7 for a, b in zip(order, spec.endpoints))
                           for order in (points, points[::-1])):
                    raise ValueError("Edge endpoints differ")
            selected.append(edge)
            keys.append(key)
        selection = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, selected)
        sizes = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [size] * len(selected))
        features = model.Rounds if kind == "round" else model.Chamfers
        count, before = features.Count, model.Body.Volume
        if not model.Body.Valid or not model.Body.IsSolid or not math.isfinite(before) or before <= 0:
            raise ValueError("Invalid input body")
        writable(token)
        stage = "execution_failed"
        if kind == "round":
            feature = features.Add(len(selected), selection, sizes)
        else:
            feature = features.AddEqualSetback(len(selected), selection, size)
        stage = "verification_failed"
        writable(token)
        after = model.Body.Volume
        generated = feature.Faces(1)
        if not (math.isfinite(after) and after > 0 and after != before and model.Body.Valid
                and model.Body.IsSolid and features.Count == count + 1 and generated.Count == len(edges)):
            raise ValueError("Body or feature verification failed")
        for i in range(1, generated.Count + 1):
            geom = generated.Item(i).Geometry
            if kind == "round":
                if geom.Type != Geometry.igCylinder or not math.isclose(geom.Radius, size, abs_tol=1e-8):
                    raise ValueError("Generated fillet radius differs")
            elif geom.Type != Geometry.igPlane or after >= before:
                raise ValueError("Expected planar external chamfer")
        return dict(status="verified", volume_mm3=after * 1e9, generated_faces=generated.Count)
    except Exception as exc:
        return dict(status=stage, error=str(exc), may_have_modified=stage != "rejected")


def se_create_edge_round(target_token: str, edges: list[EdgeSelection], radius: float) -> dict:
    """Round selected edges. Indices are zero-based. Radius and optional endpoints are metres."""
    return apply_edges("round", target_token, edges, radius)


def se_create_edge_chamfer(target_token: str, edges: list[EdgeSelection], setback: float) -> dict:
    """Chamfer selected external edges. Indices are zero-based. Setback and endpoints are metres."""
    return apply_edges("chamfer", target_token, edges, setback)


if __name__ == "__main__":
    server = startup_server(mcp)
    register_tool(server, se_identify_active_document, read_only=True)
    register_tool(server, se_create_edge_round, destructive=True)
    register_tool(server, se_create_edge_chamfer, destructive=True)
    server.run()
