"""Registered MCP template management tests with temporary profile fixtures."""

import asyncio
import json
import sys
from unittest.mock import Mock

import pytest
from fastmcp import Client
from pywintypes import com_error

from solidedge_mcp import server
from solidedge_mcp.backends.com_thread import com_thread
from solidedge_mcp.backends.connection import SolidEdgeConnection
from solidedge_mcp.backends.documents import DocumentManager
from solidedge_mcp.backends.preference_startup import UnavailablePreferenceProvider
from solidedge_mcp.backends.template_preferences import PreferenceError, TemplatePreferenceStore
from solidedge_mcp.tools import documents, template_management

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows template paths")
URI = "solidedge://templates/preferences"
HEADER = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")


@pytest.fixture
def configured(tmp_path, monkeypatch):
    profile = tmp_path / "LocalAppData"
    profile.mkdir()
    providers = {
        channel: TemplatePreferenceStore(channel, profile=lambda: (profile, "fixture-sid"))
        for channel in ("development", "stable")
    }
    providers[None] = None
    providers["offline"] = UnavailablePreferenceProvider(
        "unsupported_profile_volume", "Fixture volume is unavailable.", "stable"
    )
    monkeypatch.setattr(server, "provision_preferences", providers.__getitem__)
    template = tmp_path / "example.par"
    template.write_bytes(HEADER)
    return providers, template, profile


def _client(channel):
    return Client(server.create_server(preference_channel=channel))


async def _preferences(client):
    contents = await client.read_resource(URI)
    assert contents[0].mimeType == "application/json"
    return json.loads(contents[0].text)


async def _tool(client, name, arguments):
    result = await client.call_tool(name, arguments)
    assert result.data is not None
    return result.data


def _forbid_worker(monkeypatch):
    run = Mock(side_effect=AssertionError("unexpected COM worker dispatch"))
    monkeypatch.setattr(com_thread, "run", run)
    return run


def _set(revision, template, **overrides):
    return {
        "action": "set", "target_type": "part", "expected_revision": revision,
        "confirm": True, "template": str(template), **overrides,
    }


def test_registered_resource_and_provider_isolation(configured, monkeypatch):
    providers, _, profile = configured
    worker = _forbid_worker(monkeypatch)
    for channel in ("stable", "development"):
        monkeypatch.setattr(
            providers[channel], "_probe", Mock(side_effect=AssertionError("unexpected probe")),
        )

    async def verify():
        async with (
            _client(None) as legacy,
            _client("stable") as stable,
            _client("development") as development,
            _client("offline") as offline,
        ):
            legacy_data = await _preferences(legacy)
            assert legacy_data == {
                "status": "legacy", "scope": "mcp_user", "channel": None,
                "schema_version": None, "revision": None, "preferences": {},
            }
            unavailable = await _preferences(offline)
            assert unavailable["status"] == "unavailable"
            assert unavailable["channel"] == "stable"
            assert unavailable["reason"] == "unsupported_profile_volume"
            left = await _preferences(stable)
            right = await _preferences(development)
            assert left["revision"] != right["revision"]
            for value, channel in ((left, "stable"), (right, "development")):
                assert value == {"status": "ok", "scope": "mcp_user", "channel": channel,
                                 "schema_version": 1, "revision": value["revision"],
                                 "preferences": dict.fromkeys(
                                     ("part", "assembly", "sheet_metal", "draft"),
                                     {"state": "unset"},
                                 )}
            for client, expected in ((legacy, "legacy"), (offline, "unavailable")):
                result = await _tool(client, "update_template_preference", {
                    "action": "remove", "target_type": "part",
                    "expected_revision": left["revision"], "confirm": True,
                })
                assert result["status"] == expected

    asyncio.run(verify())
    worker.assert_not_called()
    assert not list(profile.iterdir())


def test_registered_mutation_validates_raw_types_and_closed_action_fields(configured, monkeypatch):
    providers, template, profile = configured
    worker = _forbid_worker(monkeypatch)
    store = providers["development"]
    update = Mock(wraps=store.update)
    monkeypatch.setattr(store, "update", update)

    async def verify():
        async with _client("development") as client:
            revision = (await _preferences(client))["revision"]
            valid = _set(revision, template)
            invalid = [dict(valid, confirm=value) for value in (False, 1, 1.0, "true", None)]
            invalid += [
                {key: value for key, value in valid.items() if key != omitted}
                for omitted in ("confirm", "template", "expected_revision")
            ]
            invalid += [
                dict(valid, action="remove"), dict(valid, action="remove", template=None),
                dict(valid, channel="stable"), dict(valid, configuration_path="anything"),
                dict(valid, target_type="weldment"), dict(valid, target_type="auto"),
                dict(valid, template=7), dict(valid, expected_revision=7),
            ]
            for request in invalid:
                result = await client.call_tool(
                    "update_template_preference", request, raise_on_error=False,
                )
                assert result.is_error or result.data["reason"] == "invalid_request", request
            update.assert_not_called()
            assert not list(profile.iterdir())

            incompatible = await _tool(
                client, "update_template_preference",
                dict(valid, template=str(template.with_suffix(".dft"))),
            )
            assert incompatible["reason"] == "template_type_mismatch"
            relative = await _tool(
                client, "update_template_preference", dict(valid, template="relative.par"),
            )
            assert relative["reason"] == "invalid_template_path"
            assert not list(profile.iterdir())

    asyncio.run(verify())
    worker.assert_not_called()


def test_registered_set_remove_revision_and_channel_contract(configured, monkeypatch):
    providers, template, _ = configured
    worker = _forbid_worker(monkeypatch)

    async def verify():
        async with _client("development") as development, _client("stable") as stable:
            revision = (await _preferences(development))["revision"]
            request = _set(revision, template)
            cross = await _tool(stable, "update_template_preference", request)
            assert cross["reason"] == "preference_conflict"
            assert not providers["stable"].path.parent.exists()
            updated = await _tool(development, "update_template_preference", request)
            assert updated["status"] == "updated"
            assert updated["channel"] == "development"
            assert updated["preferences"]["part"] == {"state": "configured", "path": str(template)}
            assert (await _preferences(development))["revision"] == updated["revision"]
            stale = await _tool(development, "update_template_preference", request)
            assert stale["reason"] == "preference_conflict"
            assert stale["revision"] == updated["revision"]
            removed = await _tool(development, "update_template_preference", {
                "action": "remove", "target_type": "part",
                "expected_revision": updated["revision"], "confirm": True,
            })
            assert removed["status"] == "updated"
            assert removed["preferences"]["part"] == {"state": "unset"}

    asyncio.run(verify())
    worker.assert_not_called()


def test_registered_resource_reports_invalid_entries_corruption_and_unreadability(
    configured, monkeypatch,
):
    providers, template, _ = configured
    worker = _forbid_worker(monkeypatch)
    store = providers["development"]
    store.path.parent.mkdir(parents=True)
    store.path.write_bytes(b"schema_version=1\n[template_preferences]\npart=7\n")

    async def verify():
        async with _client("development") as client:
            good = await _preferences(client)
            assert good["preferences"]["part"] == {
                "state": "invalid", "reason": "invalid_value_type",
            }
            corrupt = b"corrupt [["
            store.path.write_bytes(corrupt)
            state = await _preferences(client)
            assert state["status"] == "error"
            assert state["reason"] == "configuration_corrupt"
            assert state["revision"] is None
            result = await _tool(
                client, "update_template_preference", _set(good["revision"], template),
            )
            assert result["reason"] == "configuration_corrupt"
            assert store.path.read_bytes() == corrupt
            assert list(store.path.parent.iterdir()) == [store.path]
            monkeypatch.setattr(store, "_read_bytes", Mock(side_effect=PreferenceError(
                "configuration_unreadable", "Fixture denies read.",
            )))
            denied = await _preferences(client)
            assert denied["status"] == "error"
            assert denied["reason"] == "configuration_unreadable"

    asyncio.run(verify())
    worker.assert_not_called()


def test_registered_mutation_preserves_uncertain_completion_revision(configured, monkeypatch):
    providers, template, _ = configured
    store = providers["development"]
    worker = _forbid_worker(monkeypatch)
    monkeypatch.setattr(store, "_observe_revision", lambda: None)

    async def verify():
        async with _client("development") as client:
            revision = (await _preferences(client))["revision"]
            result = await _tool(client, "update_template_preference", _set(revision, template))
            assert result["reason"] == "completion_uncertain"
            assert result["revision"] is None
            observed = await _preferences(client)
            assert observed["revision"] != revision
            assert observed["preferences"]["part"]["path"] == str(template)

    asyncio.run(verify())
    worker.assert_not_called()


def _preview(operation, **fields):
    return {"action": "preview", "operation": operation, "target_type": "part", **fields}


def test_registered_preview_explicit_managed_blocked_and_discovery_off(configured, monkeypatch):
    _, template, _ = configured
    worker = _forbid_worker(monkeypatch)

    async def verify():
        async with _client("development") as client, _client("offline") as offline:
            revision = (await _preferences(client))["revision"]
            explicit = await _tool(offline, "inspect_templates", _preview(
                "import", template=str(template), template_selection_origin="user_assisted",
            ))
            assert explicit["status"] == "resolved"
            assert explicit["source_validation"] == explicit["translation_verification"] == (
                "not_performed"
            )
            assert explicit["template_selection"]["source"] == "user_assisted"
            assert explicit["template_selection"]["effective_path"] is None
            assert explicit["template_selection"]["native_use"] == "not_attempted"
            assert explicit["native_lookup_attempted"] is False
            assert explicit["native_execution_attempted"] is False
            blocked = await _tool(offline, "inspect_templates", _preview("import"))
            assert blocked["reason"] == "preference_storage_unavailable"
            assert blocked["native_lookup_attempted"] is False
            discovered = await _tool(
                offline, "inspect_templates", {"action": "discover", "target_type": "part"},
            )
            assert discovered["reason"] == "discovery_not_enabled"
            assert discovered["native_execution_attempted"] is False
            assert (await _preferences(client))["revision"] == revision

            updated = await _tool(client, "update_template_preference", _set(revision, template))
            managed = await _tool(client, "inspect_templates", _preview("create"))
            assert managed["template_selection"]["source"] == "mcp_user_preference"
            assert managed["template_selection"]["selected_path"] == str(template)
            assert managed["native_lookup_attempted"] is False
            missing = await _tool(
                client, "inspect_templates",
                _preview("import", template=str(template) + ".missing"),
            )
            assert missing["reason"] == "invalid_template"
            assert missing["status"] == "input_required"
            assert (await _preferences(client))["revision"] == updated["revision"]

    asyncio.run(verify())
    worker.assert_not_called()


@pytest.mark.parametrize("lookup", ["success", "failure", "disconnected"])
def test_registered_native_preview_only_dispatches_cached_default(configured, monkeypatch, lookup):
    _, template, _ = configured
    app = Mock()
    app.GetDefaultTemplatePath.return_value = str(template)
    if lookup == "failure":
        app.GetDefaultTemplatePath.side_effect = com_error(-2147467259, "mocked", None, None)
    connection = SolidEdgeConnection()
    connection.application = app
    connection._is_connected = lookup != "disconnected"
    connection.connect = Mock(side_effect=AssertionError("unexpected reconnect"))
    monkeypatch.setattr(template_management, "connection", connection)
    worker = Mock(side_effect=lambda fn: fn())
    monkeypatch.setattr(com_thread, "run", worker)

    async def verify():
        async with _client("development") as client:
            result = await _tool(client, "inspect_templates", _preview("import"))
            assert result["native_execution_attempted"] is False
            assert result["native_lookup_attempted"] is (lookup != "disconnected")
            assert result["native_use"] == "not_attempted"
            if lookup == "success":
                assert result["template_selection"]["source"] == "native_application_default"
                assert result["template_selection"]["effective_path"] is None
            elif lookup == "failure":
                assert result["reason"] == "default_lookup_failed"
                assert result["hresult"] == "0x80004005"
            else:
                assert result["reason"] == "application_unavailable"

    asyncio.run(verify())
    worker.assert_called_once()
    connection.connect.assert_not_called()
    app.Documents.Add.assert_not_called()
    app.Documents.OpenWithTemplate.assert_not_called()
    app.Activate.assert_not_called()
    app.SetDefaultTemplatePath.assert_not_called()
    assert app.GetDefaultTemplatePath.call_count == int(lookup != "disconnected")


def test_registered_provenance_preview_execute_parity_and_no_persistence(configured, monkeypatch):
    _, template, _ = configured
    source = template.with_suffix(".igs")
    source.write_bytes(b"offline source")
    app = Mock()
    doc = Mock(Name="Imported", Type=1)
    app.ActiveDocument = doc
    app.Documents.OpenWithTemplate.return_value = doc
    app.Documents.Open.return_value = doc
    manager = DocumentManager(Mock(**{"get_application.return_value": app}))
    add = Mock(return_value={"status": "created"})
    monkeypatch.setattr(manager, "_add_native_document", add)
    monkeypatch.setattr(documents, "doc_manager", manager)
    monkeypatch.setattr(com_thread, "run", lambda fn, *args, **kwargs: fn(*args, **kwargs))

    async def verify():
        async with _client("development") as client:
            revision = (await _preferences(client))["revision"]
            for name in ("create_document", "import_file"):
                base = {"file_path": str(source)} if name == "import_file" else {}
                missing = await _tool(
                    client, name, dict(base, template_selection_origin="user_assisted"),
                )
                assert missing["reason"] == "template_origin_requires_explicit_template"
                unsupported = await client.call_tool(
                    name, dict(base, template=str(template), template_selection_origin="unknown"),
                    raise_on_error=False,
                )
                assert unsupported.is_error
            add.assert_not_called()
            app.Documents.OpenWithTemplate.assert_not_called()

            assert (await _tool(client, "import_file", {"file_path": str(source)}))["status"] == (
                "imported"
            )
            app.Documents.Open.assert_called_once_with(str(source))
            for operation, name, base in (
                ("create", "create_document", {}),
                ("import", "import_file", {"file_path": str(source)}),
            ):
                fields = {"template": str(template), "template_selection_origin": "user_assisted"}
                preview = await _tool(client, "inspect_templates", _preview(operation, **fields))
                executed = await _tool(client, name, {**base, **fields})
                assert executed["template_selection"] == {
                    **preview["template_selection"], "native_use": "result_verified",
                }
                if operation == "import":
                    assert executed["template_source"] == "explicit"
            assert (await _preferences(client))["revision"] == revision

    asyncio.run(verify())
    add.assert_called_once()
    app.Documents.OpenWithTemplate.assert_called_once_with(str(source), str(template))
    app.GetDefaultTemplatePath.assert_not_called()


@pytest.mark.parametrize(("legacy_result", "user_assisted"), [
    ({"status": "created", "type": "Weldment"}, True),
    ({"status": "created", "type": "Weldment"}, False),
    ({"error": "Simulated creation error."}, True),
    ({"status": "partial", "document_may_exist": True}, True),
])
def test_registered_weldment_provenance_keeps_existing_explicit_route(
    configured, monkeypatch, legacy_result, user_assisted,
):
    _, template, _ = configured
    weldment = template.with_suffix(".pwd")
    weldment.write_bytes(b"fixture")
    manager = Mock()
    manager.create_weldment.return_value = dict(legacy_result)
    monkeypatch.setattr(documents, "doc_manager", manager)
    monkeypatch.setattr(com_thread, "run", lambda fn, *args, **kwargs: fn(*args, **kwargs))

    async def verify():
        async with _client("offline") as client:
            arguments = {"type": "weldment", "template": str(weldment)}
            expected = dict(legacy_result)
            if user_assisted:
                arguments["template_selection_origin"] = "user_assisted"
                if legacy_result.get("status") == "created":
                    expected["template_selection"] = {
                        "source": "user_assisted",
                        "target_type": "weldment",
                        "selected_path": str(weldment),
                        "effective_path": None,
                        "file_compatibility": "not_checked",
                        "native_lookup_attempted": False,
                        "native_use": "unconfirmed",
                    }
            assert await _tool(client, "create_document", arguments) == expected

    asyncio.run(verify())
    manager.create_weldment.assert_called_once_with(template=str(weldment))


def test_registered_managed_workflow_and_legacy_routes_share_no_preference_writes(
    configured, monkeypatch,
):
    providers, template, _ = configured
    source = template.with_suffix(".igs")
    source.write_bytes(b"offline source")
    created = []

    class Inventory:
        Count = property(lambda self: len(created))

        def Item(self, index):
            return created[index - 1]

    collection = Inventory()
    app = Mock(Documents=collection)

    def add(*_args):
        doc = Mock(Name="Created", Type=1, FullName="")
        doc._oleobj_.QueryInterface.return_value = object()
        created.append(doc)
        app.ActiveDocument = doc
        return doc

    imported = Mock(Name="Imported", Type=1)
    collection.Add = Mock(side_effect=add)
    collection.Open = Mock(return_value=imported)

    def translate(*_args):
        app.ActiveDocument = imported
        return imported

    collection.OpenWithTemplate = Mock(side_effect=translate)
    manager = DocumentManager(Mock(**{"get_application.return_value": app}))
    monkeypatch.setattr(documents, "doc_manager", manager)
    worker = _forbid_worker(monkeypatch)

    async def verify():
        async with _client("development") as dev, _client(None) as legacy:
            revision = (await _preferences(dev))["revision"]
            updated = await _tool(dev, "update_template_preference", _set(revision, template))
            previews = {
                operation: await _tool(dev, "inspect_templates", _preview(operation))
                for operation in ("create", "import")
            }
            before = providers["development"].path.read_bytes()
            worker.assert_not_called()
            worker.side_effect = lambda fn, *args, **kwargs: fn(*args, **kwargs)
            actual = {
                "create": await _tool(dev, "create_document", {}),
                "import": await _tool(dev, "import_file", {
                    "file_path": str(source), "target_type": "part",
                }),
            }
            for operation, response in actual.items():
                assert response["template_selection"] == {
                    **previews[operation]["template_selection"], "native_use": "result_verified",
                }
                assert response["template_selection"]["source"] == "mcp_user_preference"

            old_create = await _tool(legacy, "create_document", {})
            old_import = await _tool(legacy, "import_file", {"file_path": str(source)})
            assert old_create["template_selection"]["source"] == "native_progid_only"
            assert old_import["status"] == "imported"
            assert "template_selection" not in old_import
            assert (await _preferences(dev))["revision"] == updated["revision"]
            assert providers["development"].path.read_bytes() == before

    asyncio.run(verify())
    assert [entry.args for entry in collection.Add.call_args_list] == [
        ("SolidEdge.PartDocument", str(template)), ("SolidEdge.PartDocument",),
    ]
    collection.OpenWithTemplate.assert_called_once_with(str(source), str(template))
    collection.Open.assert_called_once_with(str(source))
    app.GetDefaultTemplatePath.assert_not_called()
