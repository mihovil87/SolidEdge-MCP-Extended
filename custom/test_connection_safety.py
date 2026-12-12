"""Exercise the connection policy with native pywin32 exception objects and mocked COM."""

import asyncio
import runpy
from pathlib import Path
from unittest.mock import Mock, PropertyMock

import extension
import pytest
from fastmcp import Client
from pywintypes import com_error
from solidedge_mcp.backends import connection as backend
from solidedge_mcp.server import create_server

UNAVAILABLE = -2147221021
ACCESS_DENIED = -2147024891
SERVER_EXEC_FAILURE = -2146959355
PRIVATE_TEXT = r"C:\Users\private\file.par token=secret"


@pytest.fixture
def proxy(monkeypatch):
    app = Mock(Version="221.00.00.114", Visible=True, Caption="Solid Edge")
    attach = Mock(return_value=app)
    dispatch = Mock(return_value=app)
    monkeypatch.setattr(backend.win32com.client, "GetActiveObject", attach)
    monkeypatch.setattr(backend.win32com.client, "Dispatch", dispatch)
    return app, attach, dispatch


def test_attach_only_success(proxy):
    app, attach, dispatch = proxy
    conn = backend.SolidEdgeConnection()
    assert conn.connect(False) == {
        "status": "connected",
        "version": "221.00.00.114",
        "visible": True,
        "caption": "Solid Edge",
        "activation_attempted": False,
    }
    attach.assert_called_once_with("SolidEdge.Application")
    dispatch.assert_not_called()
    assert conn.get_application() is app


@pytest.mark.parametrize(
    ("failure", "hresult", "uncertain"),
    [
        (com_error(UNAVAILABLE, PRIVATE_TEXT, None, None), "0x800401E3", True),
        (com_error(ACCESS_DENIED, PRIVATE_TEXT, None, None), "0x80070005", False),
        (com_error(-2147467259, PRIVATE_TEXT, None, None), "0x80004005", False),
        (RuntimeError("0x800401E3 " + PRIVATE_TEXT), None, False),
        (
            com_error(
                -2147352567, PRIVATE_TEXT, (0, None, PRIVATE_TEXT, None, 0, UNAVAILABLE), None
            ),
            "0x80020009",
            False,
        ),
    ],
)
def test_attach_only_never_activates(proxy, monkeypatch, caplog, failure, hresult, uncertain):
    _, attach, dispatch = proxy
    monkeypatch.setenv("SOLIDEDGE_MCP_DEBUG", "1")
    attach.side_effect = failure
    conn = backend.SolidEdgeConnection()
    result = conn.connect(False)
    assert result["status"] == "error"
    assert result["stage"] == "attach"
    assert result["activation_attempted"] is False
    assert result.get("hresult") == hresult
    assert not conn.is_connected()
    assert PRIVATE_TEXT not in repr(result) + caplog.text
    assert "secret" not in repr(result) + caplog.text
    assert "traceback" not in result
    assert "licen" not in repr(result).lower()
    if uncertain:
        assert len(result["possible_causes"]) == 2
        assert "not accessible" in result["possible_causes"][1]
    else:
        assert "possible_causes" not in result
    if hresult == "0x80020009":
        assert result["effective_hresult"] == "0x800401E3"
    dispatch.assert_not_called()


@pytest.mark.parametrize("kwargs", [{}, {"start_if_needed": True}])
@pytest.mark.parametrize(
    "failure",
    [
        com_error(ACCESS_DENIED),
        com_error(-2147467259),
        com_error(-2147352567, None, (0, None, None, None, 0, UNAVAILABLE), None),
        ValueError("0x800401E3"),
    ],
)
def test_startup_permission_still_rejects_unexpected_errors(proxy, kwargs, failure):
    _, attach, dispatch = proxy
    attach.side_effect = failure
    result = backend.SolidEdgeConnection().connect(**kwargs)
    assert result["stage"] == "attach"
    assert result["activation_attempted"] is False
    dispatch.assert_not_called()


@pytest.mark.parametrize("kwargs", [{}, {"start_if_needed": True}])
@pytest.mark.parametrize("code", [UNAVAILABLE, 0x800401E3])
def test_expected_attach_error_permits_one_fallback(proxy, kwargs, code):
    app, attach, dispatch = proxy
    attach.side_effect = com_error(code)
    result = backend.SolidEdgeConnection().connect(**kwargs)
    assert result["status"] == "connected"
    assert result["activation_attempted"] is True
    assert result["attach_error"]["hresult"] == "0x800401E3"
    assert app.Visible is True
    dispatch.assert_called_once_with("SolidEdge.Application")


def test_activation_failure_keeps_original_attach_error(proxy):
    _, attach, dispatch = proxy
    attach.side_effect = com_error(UNAVAILABLE)
    dispatch.side_effect = com_error(SERVER_EXEC_FAILURE, PRIVATE_TEXT, None, None)
    conn = backend.SolidEdgeConnection()
    result = conn.connect()
    assert result["status"] == "error"
    assert result["stage"] == "activation"
    assert result["hresult"] == "0x80080005"
    assert result["activation_attempted"] is True
    assert result["attach_error"]["stage"] == "attach"
    assert result["attach_error"]["hresult"] == "0x800401E3"
    assert "secret" not in repr(result)
    dispatch.assert_called_once()
    assert not conn.is_connected()


@pytest.mark.parametrize("fallback", [False, True])
def test_info_read_failure_after_obtaining_proxy(proxy, fallback):
    app, attach, dispatch = proxy
    if fallback:
        attach.side_effect = com_error(UNAVAILABLE)
    type(app).Caption = PropertyMock(side_effect=com_error(ACCESS_DENIED))
    conn = backend.SolidEdgeConnection()
    result = conn.connect(fallback)
    assert result["stage"] == "information_read"
    assert result["hresult"] == "0x80070005"
    assert result["activation_attempted"] is fallback
    assert ("attach_error" in result) is fallback
    assert not conn.is_connected()
    assert conn.application is app
    assert dispatch.call_count == int(fallback)


@pytest.mark.parametrize("dead", [False, True])
def test_cached_proxy_reuse_or_replacement(proxy, dead):
    app, attach, dispatch = proxy
    conn = backend.SolidEdgeConnection()
    cached = Mock(Version="221.00.00.114", Visible=True, Caption="Solid Edge")
    conn.application = cached
    conn._is_connected = True
    conn.on_disconnect = Mock()
    if dead:
        type(cached).Version = PropertyMock(side_effect=com_error(-2147023174))
    assert conn.connect(False)["activation_attempted"] is False
    assert conn.get_application() is (app if dead else cached)
    assert conn.on_disconnect.call_count == int(dead)
    assert attach.call_count == int(dead)
    dispatch.assert_not_called()


def test_server_startup_never_checks_for_updates(monkeypatch):
    from fastmcp import settings
    from fastmcp.utilities import version_check
    from solidedge_mcp.server import startup_server

    lookup = Mock(side_effect=AssertionError("unexpected version lookup"))
    monkeypatch.setattr(version_check, "get_latest_version", lookup)
    monkeypatch.setattr(settings, "check_for_updates", "stable")
    startup_server()
    assert settings.check_for_updates == "off"
    assert version_check.check_for_newer_version() is None
    lookup.assert_not_called()


def test_extended_entry_point_preserves_surface_and_connection_defaults(monkeypatch, proxy):
    server = create_server()
    inherited = {item.name: item for item in asyncio.run(server.list_tools())}
    inherited_resources = asyncio.run(server.list_resources())
    inherited_templates = asyncio.run(server.list_resource_templates())
    inherited_prompts = asyncio.run(server.list_prompts())
    monkeypatch.setattr(extension, "mcp", server)
    monkeypatch.setattr(server, "run", Mock())
    runpy.run_path(str(Path(__file__).with_name("parametric_server.py")), run_name="__main__")
    server.run.assert_called_once_with()

    tools = {item.name: item for item in asyncio.run(server.list_tools())}
    assert len(tools) == 140
    # FastMCP 3 can copy components when listing them. Check the actual handlers.
    for name, original in inherited.items():
        current = tools[name]
        assert current == original, name
        if hasattr(original, "fn"):
            assert current.fn is original.fn, name
        else:
            assert current.handler is original.handler, name
            assert current.adapter is original.adapter, name
    assert set(tools) - set(inherited) == {
        "se_identify_active_document",
        "se_find_geometry",
        "se_create_edge_round",
        "se_create_edge_chamfer",
        "se_create_parametric_rectangle",
        "se_create_parametric_polygon",
        "se_create_parametric_circle",
        "se_create_cutout_arrangement",
        "se_create_multi_profile_cutout",
        "se_link_dimension",
        "se_get_sketch_geometry",
        "se_get_sketch_constraints",
        "sketch_dimension",
        "se_select_existing_profile",
        "se_create_persistent_sketch",
        "se_native_sketch_profile",
        "se_sketch_position",
    }
    assert inherited_resources == asyncio.run(server.list_resources())
    assert inherited_templates == asyncio.run(server.list_resource_templates())
    assert inherited_prompts == asyncio.run(server.list_prompts())

    _, attach, dispatch = proxy
    attach.side_effect = com_error(UNAVAILABLE)
    monkeypatch.setattr(
        "solidedge_mcp.tools.connection.connection", backend.SolidEdgeConnection()
    )

    async def verify_protocol():
        async with Client(server) as client:
            assert 'manage_connection(action="connect", start_if_needed=false)' in (
                client.initialize_result.instructions
            )
            listed = await client.list_tools()
            connection_tool = next(tool for tool in listed if tool.name == "manage_connection")
            properties = connection_tool.inputSchema["properties"]
            assert properties["action"]["default"] == "connect"
            assert properties["action"]["enum"] == ["connect", "disconnect", "quit", "activate"]
            assert properties["start_if_needed"]["default"] is True
            assert len(listed) == 140
            assert connection_tool.inputSchema["additionalProperties"] is False
            layout_tool = next(t for t in listed if t.name == "se_create_cutout_arrangement")
            schema = layout_tool.inputSchema
            mapping = schema["properties"]["layout"]["discriminator"]["mapping"]
            assert set(mapping) == {"circular", "linear", "rectangular"}
            for ref in mapping.values():
                assert ref.startswith("#/$defs/")
                assert ref.split("/")[-1] in schema["$defs"]
            dimension_tool = next(tool for tool in listed if tool.name == "sketch_dimension")
            dimension_properties = dimension_tool.inputSchema["properties"]
            assert dimension_properties["action"]["enum"] == ["inspect", "add_length"]
            assert dimension_properties["profile_set_index"]["minimum"] == 1
            assert dimension_tool.annotations.readOnlyHint is False
            error = await client.call_tool(
                "manage_connection", {"action": "connect", "start_if_needed": False}
            )
            assert error.data["activation_attempted"] is False
            dispatch.assert_not_called()
            success = await client.call_tool("manage_connection", {})
            assert success.data["activation_attempted"] is True
            dispatch.assert_called_once()

    asyncio.run(verify_protocol())
