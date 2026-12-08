"""MAINT-03d-1 startup and Windows profile tests with isolated fixture storage."""

import asyncio
import ctypes
import stat
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from fastmcp import Client

from solidedge_mcp import server
from solidedge_mcp.backends.com_thread import com_thread
from solidedge_mcp.backends.documents import DocumentManager
from solidedge_mcp.backends.preference_startup import (
    CHANNEL_ENV,
    UnavailablePreferenceProvider,
    preference_provider_for_call,
    provision_preferences,
)
from solidedge_mcp.backends.template_preferences import (
    PreferenceError,
    TemplatePreferenceStore,
    _qualify_windows_profile,
)
from solidedge_mcp.tools import documents

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows preference service")
HEADER = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")


@pytest.fixture
def windows_volume(tmp_path, monkeypatch):
    """Keep actual directory inspection, simulated mapping, volume and handle results."""
    import win32api
    import win32con
    import win32file

    root = tmp_path / "LocalAppData"
    root.mkdir()
    handle = Mock()
    drive = Mock(return_value=win32con.DRIVE_FIXED)
    mapping = Mock(return_value="\\Device\\HarddiskVolume42\0\\stale\0")
    mount = Mock(return_value=root.anchor)
    volume = Mock(return_value=("fixture", 42, 255, win32con.FILE_PERSISTENT_ACLS, "NTFS"))
    open_directory = Mock(return_value=handle)
    final = Mock(return_value="\\\\?\\" + str(root))
    file_info = Mock(return_value=(stat.FILE_ATTRIBUTE_DIRECTORY, None, None, None, 42))
    monkeypatch.setattr(win32file, "GetDriveType", drive)
    monkeypatch.setattr(win32file, "QueryDosDevice", mapping)
    monkeypatch.setattr(win32file, "GetVolumePathName", mount)
    monkeypatch.setattr(win32api, "GetVolumeInformation", volume)
    monkeypatch.setattr(win32file, "CreateFile", open_directory)
    monkeypatch.setattr(win32file, "GetFinalPathNameByHandle", final)
    monkeypatch.setattr(win32file, "GetFileInformationByHandle", file_info)
    return SimpleNamespace(
        root=root, drive=drive, mapping=mapping, mount=mount, volume=volume, final=final,
        open_directory=open_directory, handle=handle, file_info=file_info,
    )


def test_native_windows_queries_on_fixture_directory(tmp_path):
    import win32file

    # Native Windows calls on the fixture only. This test assumes the same
    # supported local filesystem as the preference storage integration suite.
    win32file.GetVolumePathName(str(tmp_path))
    _qualify_windows_profile(tmp_path)
    assert not list(tmp_path.iterdir())


def test_simulated_supported_windows_profile_uses_directory_handle(windows_volume):
    import win32con
    import win32file

    fixture = windows_volume
    _qualify_windows_profile(fixture.root)
    fixture.drive.assert_called_once_with(fixture.root.anchor)
    fixture.mapping.assert_called_once_with(fixture.root.drive)
    fixture.mount.assert_called_once_with(str(fixture.root))
    fixture.volume.assert_called_once_with(fixture.root.anchor)
    assert fixture.open_directory.call_args.args[4] == win32con.OPEN_EXISTING
    assert fixture.open_directory.call_args.args[5] & win32file.FILE_FLAG_OPEN_REPARSE_POINT
    fixture.final.assert_called_once_with(fixture.handle, 0)
    fixture.handle.Close.assert_called_once_with()
    assert not list(fixture.root.iterdir())


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("drive", 4, "unsupported_profile_volume"),
        ("drive", 0, "unsupported_profile_volume"),
        ("drive", 2, "unsupported_profile_volume"),
        ("mapping", r"\??\C:\substituted", "unsupported_profile_volume"),
        ("mount", "C:\\mounted\\", "unsupported_profile_volume"),
        ("volume", ("fixture", 42, 255, 8, "ReFS"), "unsupported_profile_filesystem"),
        ("volume", ("fixture", 42, 255, 0, "NTFS"), "unsupported_profile_filesystem"),
        ("volume", ("fixture", 42, 255, 0x80008, "NTFS"), "unsupported_profile_filesystem"),
        ("final", r"\\?\UNC\server\share\profile", "unsafe_location"),
        ("file_info", (0x410, None, None, None, 42), "unsafe_location"),
        ("file_info", (0x10, None, None, None, 99), "unsafe_location"),
    ],
)
def test_simulated_unsupported_volumes_preserve_fixture(windows_volume, field, value, reason):
    fixture = windows_volume
    getattr(fixture, field).return_value = value
    with pytest.raises(PreferenceError) as caught:
        _qualify_windows_profile(fixture.root)
    assert caught.value.reason == reason
    assert fixture.handle.Close.call_count == fixture.open_directory.call_count
    assert not list(fixture.root.iterdir())


@pytest.mark.parametrize("stage", ["mapping", "mount", "volume", "open_directory", "final"])
def test_simulated_windows_query_errors_fail_closed(windows_volume, stage):
    import pywintypes

    fixture = windows_volume
    getattr(fixture, stage).side_effect = pywintypes.error(5, stage, "offline denied")
    with pytest.raises(PreferenceError) as caught:
        _qualify_windows_profile(fixture.root)
    assert caught.value.reason == "profile_volume_query_failed"
    assert "(5)" in str(caught.value)
    assert fixture.handle.Close.call_count == (1 if stage == "final" else 0)
    assert not list(fixture.root.iterdir())


def test_native_missing_profile_fails_before_volume_file_open(windows_volume):
    fixture = windows_volume
    fixture.root.rmdir()
    with pytest.raises(PreferenceError) as caught:
        _qualify_windows_profile(fixture.root)
    assert caught.value.reason == "profile_unavailable"
    fixture.open_directory.assert_not_called()
    assert not fixture.root.exists()


@pytest.mark.parametrize(
    ("denied", "reason"), [(True, "configuration_unreadable"), (False, "unsafe_location")],
)
def test_simulated_profile_ancestor_denial_or_reparse(windows_volume, monkeypatch, denied, reason):
    fixture = windows_volume
    lstat = Path.lstat

    def check(path):
        if path == fixture.root.parent:
            if denied:
                raise OSError(0, "offline blocked", str(path), 5)
            return SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", check)
    with pytest.raises(PreferenceError) as caught:
        _qualify_windows_profile(fixture.root)
    assert caught.value.reason == reason
    fixture.open_directory.assert_not_called()


def test_simulated_known_folder_and_revision_identity_use_same_process_token(
    windows_volume, monkeypatch,
):
    import win32api
    import win32con
    import win32security

    fixture = windows_volume
    buf = ctypes.create_unicode_buffer(str(fixture.root))
    process = object()

    class Token:
        def __int__(self):
            return 123

        Close = Mock()

    token = Token()
    monkeypatch.setattr(win32api, "GetCurrentProcess", lambda: process)
    open_token = Mock(return_value=token)
    monkeypatch.setattr(win32security, "OpenProcessToken", open_token)
    token_info = Mock(return_value=("fixture-token-sid", 0))
    monkeypatch.setattr(win32security, "GetTokenInformation", token_info)
    monkeypatch.setattr(win32security, "ConvertSidToStringSid", lambda sid: sid)

    def folder(_identifier, flags, handle, out):
        assert handle.value == int(token)
        assert flags == 0x4000
        ctypes.cast(out, ctypes.POINTER(ctypes.c_wchar_p))[0] = ctypes.cast(
            buf, ctypes.c_wchar_p
        )
        return 0

    monkeypatch.setattr(ctypes.windll.shell32, "SHGetKnownFolderPath", folder)
    release = Mock()
    monkeypatch.setattr(ctypes.windll.ole32, "CoTaskMemFree", release)
    store = TemplatePreferenceStore("stable")
    open_token.assert_called_once_with(
        process, win32con.TOKEN_QUERY | win32con.TOKEN_IMPERSONATE | win32con.TOKEN_DUPLICATE,
    )
    token_info.assert_called_once_with(token, win32security.TokenUser)
    release.assert_called_once()
    token.Close.assert_called_once()
    assert store.path.parents[2] == fixture.root
    assert store.inspect()["revision"] == TemplatePreferenceStore(
        "stable", profile=lambda: (fixture.root, "fixture-token-sid")
    ).inspect()["revision"]
    assert not list(fixture.root.iterdir())


@pytest.mark.parametrize("channel", ["", "qa", "Stable"])
def test_invalid_channel_is_unavailable_without_profile_access(monkeypatch, channel):
    # The unqualified profile hook must never run for invalid channel input.
    import win32api

    access = Mock(side_effect=AssertionError("profile access"))
    monkeypatch.setattr(win32api, "GetCurrentProcess", access)
    provider = provision_preferences(channel)
    assert isinstance(provider, UnavailablePreferenceProvider)
    assert provider.reason == "invalid_channel"
    access.assert_not_called()


def test_failed_provisioning_never_returns_legacy_provider():
    assert provision_preferences(None) is None
    for factory in (Mock(return_value=None), Mock(side_effect=OSError("private failure"))):
        unavailable = provision_preferences("stable", factory=factory)
        assert isinstance(unavailable, UnavailablePreferenceProvider)
        with pytest.raises(PreferenceError) as caught:
            unavailable.inspect()
        assert caught.value.reason == "provisioning_failed"
        assert "private failure" not in str(caught.value)


def test_startup_environment_is_explicit_and_never_used_for_imported_legacy_server(monkeypatch):
    create = Mock(return_value=object())
    monkeypatch.setattr(server, "create_server", create)
    monkeypatch.delenv(CHANNEL_ENV, raising=False)
    assert server.startup_server() is server.mcp
    assert server.mcp.preference_provider is None
    create.assert_not_called()
    for channel in ("development", "stable"):
        monkeypatch.setenv(CHANNEL_ENV, channel)
        assert server.startup_server() is create.return_value
        create.assert_called_with(preference_channel=channel)


def test_server_constructions_keep_provider_channels_and_tokens_isolated(tmp_path, monkeypatch):
    def provision(channel):
        return provision_preferences(
            channel, factory=lambda name: TemplatePreferenceStore(
                name, profile=lambda: (tmp_path, "user-a")
            ),
        )

    monkeypatch.setattr(server, "provision_preferences", provision)
    stable = server.create_server(preference_channel="stable")
    development = server.create_server(preference_channel="development")
    legacy = server.create_server()
    other_user = TemplatePreferenceStore("stable", profile=lambda: (tmp_path, "user-b"))
    assert legacy.preference_provider is None
    assert isinstance(stable.preference_provider, TemplatePreferenceStore)
    assert isinstance(development.preference_provider, TemplatePreferenceStore)
    assert stable.preference_provider.path.parent.name == "stable"
    assert development.preference_provider.path.parent.name == "development"
    providers = [stable.preference_provider, development.preference_provider, other_user]
    assert len({provider.inspect()["revision"] for provider in providers}) == len(providers)
    assert not list(tmp_path.iterdir())


def test_registered_isolation_on_one_worker_and_unavailable_bypass(tmp_path, monkeypatch):
    unavailable = UnavailablePreferenceProvider("unsupported_profile_volume", "offline fixture")
    actual = DocumentManager(Mock(**{"get_application.side_effect": AssertionError("no CAD")}))
    explicit = tmp_path / "explicit.par"
    explicit.write_bytes(HEADER)
    source = tmp_path / "source.igs"
    source.write_bytes(b"fixture")
    observed = Mock()

    def add(target, selection):
        observed(target, preference_provider_for_call(None), selection.source)
        return {"status": "created"}

    monkeypatch.setattr(actual, "_add_native_document", add)
    monkeypatch.setattr(actual, "import_file", Mock(return_value={"status": "imported"}))
    monkeypatch.setattr(documents, "doc_manager", actual)
    available = Mock(
        **{"inspect.return_value": {"preferences": {"part": {"state": "configured",
                                                             "path": str(explicit)}}}}
    )
    bindings = {"stable": unavailable, "development": available, None: None}
    monkeypatch.setattr(server, "provision_preferences", bindings.__getitem__)
    stable = server.create_server(preference_channel="stable")
    development = server.create_server(preference_channel="development")
    legacy = server.create_server()

    async def calls():
        async with Client(stable) as first, Client(development) as second, Client(legacy) as third:
            blocked = await first.call_tool("create_document", {})
            imported = await first.call_tool(
                "import_file", {"file_path": str(source), "target_type": "part"},
            )
            actual.connection.get_application.assert_not_called()
            chosen = await first.call_tool("create_document", {"template": str(explicit)})
            managed = await second.call_tool("create_document", {})
            fallback = await third.call_tool("create_document", {})
            opened = await first.call_tool("import_file", {"file_path": str(source)})
            unrelated = await first.read_resource("solidedge://guide/workflows")
            guarded = await first.call_tool(
                "app_config", {"property": "get_template", "doc_type": True},
            )
            for result in (blocked, imported):
                assert result.data["reason"] == "preference_storage_unavailable"
                assert result.data["storage_reason"] == "unsupported_profile_volume"
            assert chosen.data["template_selection"]["source"] == "explicit"
            assert managed.data["template_selection"]["source"] == "mcp_user_preference"
            assert fallback.data["template_selection"]["source"] == "native_progid_only"
            assert opened.data["status"] == "imported"
            assert unrelated
            assert guarded.data["reason"] == "unsupported_doc_type"
            actual.connection.get_application.assert_not_called()

            doc = SimpleNamespace(Name="Offline import", Type=1)
            native = Mock(ActiveDocument=doc)
            native.Documents.OpenWithTemplate.return_value = doc
            actual.connection.get_application.side_effect = None
            actual.connection.get_application.return_value = native
            explicit_import = await first.call_tool(
                "import_file", {"file_path": str(source), "template": str(explicit)},
            )
            assert explicit_import.data["template_selection"]["source"] == "explicit"
            native.Documents.OpenWithTemplate.assert_called_once_with(str(source), str(explicit))
            native.GetDefaultTemplatePath.assert_not_called()

    with ThreadPoolExecutor(max_workers=1) as worker:
        def run(fn, *args, **kwargs):
            return worker.submit(fn, *args, **kwargs).result()

        monkeypatch.setattr(com_thread, "run", run)
        asyncio.run(calls())
        assert worker.submit(preference_provider_for_call, None).result() is None
    assert observed.call_args_list == [
        call("part", stable.preference_provider, "explicit"),
        call("part", development.preference_provider, "mcp_user_preference"),
        call("part", None, "native_progid_only"),
    ]
    assert available.mock_calls == [call.inspect()]
    assert actual.preference_provider is None
    actual.connection.get_application.assert_called_once_with()
