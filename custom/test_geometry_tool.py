"""Protocol checks with a real in-memory MCP client and synthetic Part objects."""

import asyncio
import threading
from unittest.mock import Mock

import extension
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from geometry_tool import register_geometry_selection
from solidedge_mcp.server import create_server
from test_geometry_readback import CIRCLE, CYL, LINE, PLANE, fixture, request


def test_geometry_protocol(monkeypatch):
    f = fixture()
    main_thread = threading.get_ident()
    calls = []

    def live():
        calls.append(threading.get_ident())
        return f.doc

    monkeypatch.setattr(extension, "live", live)
    monkeypatch.setattr(extension, "identity", f.identity)
    monkeypatch.setattr(extension, "_target", f.identity(f.doc))
    monkeypatch.setattr(extension, "_token", "active")
    write = Mock(side_effect=AssertionError("unexpected write"))
    monkeypatch.setattr(extension, "apply_edges", write)
    server = create_server()
    register_geometry_selection(server)

    async def verify():
        async with Client(server) as client:
            name = "se_find_geometry"
            tool = next(t for t in await client.list_tools() if t.name == name)
            assert tool.annotations.readOnlyHint is True
            assert tool.annotations.destructiveHint is False
            assert tool.annotations.openWorldHint is False
            assert tool.inputSchema["required"] == ["request"]

            for invalid in [
                {"occurrence": 1},
                {"body_index": False},
                {"unit": "inch"},
                {"distance_tolerance": "1"},
                {"predicate": LINE | {"radius": 4}},
            ]:
                with pytest.raises(ToolError):
                    await client.call_tool(name, {"request": request() | invalid})
            for invalid in [
                PLANE | {"normal": [0, 0, 0]},
                LINE | {"endpoints": [[0, 0, 0], [1, 0, 0]]},
            ]:
                reply = await client.call_tool(name, {"request": request(invalid)})
                assert reply.data["status"] == "invalid_request"
            stale = await client.call_tool(name, {"request": request() | {"target_token": "old"}})
            assert stale.data["status"] == "stale_target"
            assert not calls

            for shape, status in [
                (LINE, "unique"),
                (PLANE, "ambiguous"),
                (CYL, "no_match"),
                (CIRCLE, "no_match"),
            ]:
                result = await client.call_tool(name, {"request": request(shape)})
                assert result.data["status"] == status
                assert result.data["frame"] == "part" and result.data["unit"] == "m"
                if status == "unique":
                    assert result.data["matches"][0]["paths"] == [[0, 0], [1, 0]]
            f.edge.Geometry.Type = 0
            error = await client.call_tool(name, {"request": request()})
            assert error.data["status"] == "unsupported_readback"
            f.body.Faces = Mock(side_effect=RuntimeError("private file path"))
            error = await client.call_tool(name, {"request": request()})
            assert error.data["status"] == "native_failure"
            assert "private" not in str(error.data)
            f.body.Faces.assert_called_once()

    asyncio.run(verify())
    assert len(set(calls)) == 1 and main_thread not in calls
    assert not f.doc.Dirty
    write.assert_not_called()
