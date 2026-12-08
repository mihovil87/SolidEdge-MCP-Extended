"""MAINT-03b storage checks against fixture-only Windows profiles."""

import errno
import os
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest

from solidedge_mcp.backends import template_preferences as preferences
from solidedge_mcp.backends.template_preferences import PreferenceError, TemplatePreferenceStore

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows profile and locking")


@pytest.fixture
def store(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    return TemplatePreferenceStore("development", profile=lambda: (profile, "fake-sid"))


@pytest.fixture
def template(tmp_path):
    path = tmp_path / "template.PAR"
    path.write_bytes(b"fixture")
    return str(path)


def seed(store, content):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_bytes(content)


def update(store, template_path, **overrides):
    arguments = {
        "action": "set",
        "target_type": "part",
        "template": template_path,
        "confirm": True,
        "expected_revision": store.inspect()["revision"],
    }
    return store.update(**(arguments | overrides))


def assert_error(reason, operation):
    with pytest.raises(PreferenceError) as caught:
        operation()
    assert caught.value.reason == reason
    return caught.value


def test_missing_inspection_and_remove_leave_no_directory(store):
    snapshot = store.inspect()
    assert set(snapshot["preferences"]) == {"part", "assembly", "sheet_metal", "draft"}
    assert all(entry["state"] == "unset" for entry in snapshot["preferences"].values())
    assert store.update(
        action="remove", target_type="part", confirm=True, expected_revision=snapshot["revision"]
    )["status"] == "unchanged"
    assert not store.path.parents[1].exists()


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        ({"confirm": None}, "confirmation_required"),
        ({"confirm": False}, "confirmation_required"),
        ({"confirm": 1}, "confirmation_required"),
        ({"confirm": 1.0}, "confirmation_required"),
        ({"confirm": "true"}, "confirmation_required"),
        ({"action": []}, "invalid_request"),
        ({"target_type": "weldment"}, "invalid_request"),
        ({"expected_revision": None}, "invalid_request"),
        ({"action": "remove"}, "invalid_request"),
        ({"template": "relative.par"}, "invalid_template_path"),
        ({"template": "C:\\folder\\filename.par:stream"}, "invalid_template_path"),
        ({"template": "C:\\folder\\filename.dft"}, "template_type_mismatch"),
        ({"template": 4}, "invalid_value_type"),
    ],
)
def test_invalid_mutation_does_not_create_directory(store, template, arguments, reason):
    assert_error(reason, lambda: update(store, template, **arguments))
    assert not store.path.parents[1].exists()


def test_omitted_confirmation(store, template):
    assert_error(
        "confirmation_required",
        lambda: store.update(
            action="set", target_type="part", template=template,
            expected_revision=store.inspect()["revision"],
        ),
    )
    assert not store.path.parents[1].exists()


def test_failed_file_probe_creates_no_directory(store, tmp_path):
    assert_error("default_template_missing", lambda: update(store, str(tmp_path / "absent.par")))
    assert not store.path.parents[1].exists()


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"\xff", "configuration_corrupt"),
        (b"schema_version=1\nschema_version=1\n", "configuration_corrupt"),
        (b"schema_version=1\n[template_preferences\n", "configuration_corrupt"),
        (b"schema_version=1\ntemplate_preferences=[]\n", "configuration_corrupt"),
        (b"", "unsupported_schema"),
        (b"schema_version=true\n", "unsupported_schema"),
        (b"schema_version=2\n", "unsupported_schema"),
        (b"schema_version=1.0\n", "unsupported_schema"),
        (b'schema_version="1"\n', "unsupported_schema"),
    ],
)
def test_invalid_config_never_rewritten(store, template, content, reason):
    revision = store.inspect()["revision"]
    seed(store, content)
    assert_error(reason, store.inspect)
    assert_error(
        reason,
        lambda: store.update(
            action="set", target_type="part", template=template, confirm=True,
            expected_revision=revision,
        ),
    )
    assert store.path.read_bytes() == content
    assert list(store.path.parent.iterdir()) == [store.path]


def test_inaccessible_config(store, monkeypatch):
    def unreadable(_path):
        raise PermissionError(errno.EACCES, "fixture access denied")

    seed(store, b"schema_version=1\n")
    monkeypatch.setattr(Path, "read_bytes", unreadable)
    assert_error("configuration_unreadable", store.inspect)
    assert list(store.path.parent.iterdir()) == [store.path]


def test_native_missing_config_and_channel_directory_are_empty(store):
    store.path.parents[1].mkdir()
    with pytest.raises(FileNotFoundError) as caught:
        store.path.parent.lstat()
    assert caught.value.winerror in (2, 3)
    missing_directory = store.inspect()
    assert not store.path.parent.exists()

    store.path.parent.mkdir()
    with pytest.raises(FileNotFoundError) as caught:
        store.path.lstat()
    assert caught.value.winerror in (2, 3)
    assert store.inspect() == missing_directory
    assert not list(store.path.parent.iterdir())

    store.path.write_bytes(b"schema_version = 1\n")
    assert store.inspect()["revision"] != missing_directory["revision"]
    assert list(store.path.parent.iterdir()) == [store.path]


@pytest.mark.parametrize("winerror", [15, 21, 53, 67, 161, 1203])
@pytest.mark.parametrize("operation", ["profile_lstat", "parent_lstat", "file_lstat", "read"])
def test_simulated_windows_availability_failures(store, template, monkeypatch, winerror, operation):
    seed(store, b"schema_version = 1\n")
    revision = store.inspect()["revision"]
    original_lstat = Path.lstat
    original_read = Path.read_bytes
    failed_path = {
        "profile_lstat": store.path.parents[2],
        "parent_lstat": store.path.parent,
        "file_lstat": store.path,
        "read": store.path,
    }[operation]
    fault = OSError(0, "simulated Windows failure", str(failed_path), winerror)
    if winerror in (15, 53, 67, 161):
        assert isinstance(fault, FileNotFoundError)

    def lstat(path):
        if operation != "read" and path == failed_path:
            raise fault
        return original_lstat(path)

    def read(path):
        if operation == "read" and path == failed_path:
            raise fault
        return original_read(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(Path, "read_bytes", read)
    assert assert_error("configuration_unreadable", store.inspect).__cause__ is fault
    assert_error(
        "configuration_unreadable",
        lambda: store.update(
            action="set", target_type="part", template=template, confirm=True,
            expected_revision=revision,
        ),
    )
    assert original_read(store.path) == b"schema_version = 1\n"
    assert list(store.path.parent.iterdir()) == [store.path]


@pytest.mark.parametrize("code", [errno.EACCES, errno.EIO, errno.ENOENT])
@pytest.mark.parametrize("operation", ["parent_lstat", "read"])
def test_unqualified_io_failure_is_not_absence(store, monkeypatch, code, operation):
    seed(store, b"schema_version = 1\n")
    original = Path.lstat

    def lstat(path):
        if path == store.path.parent:
            raise OSError(code, "simulated ancestor failure")
        return original(path)

    def read(_path):
        raise OSError(code, "simulated read failure")

    if operation == "parent_lstat":
        monkeypatch.setattr(Path, "lstat", lstat)
    else:
        monkeypatch.setattr(Path, "read_bytes", read)
    assert_error("configuration_unreadable", store.inspect)


def test_native_disappearance_between_inspection_and_file_read(store, monkeypatch):
    seed(store, b"schema_version = 1\n")
    original = Path.read_bytes

    def read(path):
        path.unlink()
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    assert store.inspect()["revision"].endswith(":missing")
    assert not list(store.path.parent.iterdir())


def test_missing_profile_cannot_be_created_by_mutation(store, template):
    revision = store.inspect()["revision"]
    profile = store.path.parents[2]
    profile.rmdir()
    assert_error("profile_unavailable", store.inspect)
    assert_error(
        "profile_unavailable",
        lambda: store.update(
            action="set", target_type="part", template=template, confirm=True,
            expected_revision=revision,
        ),
    )
    assert not profile.exists()


def test_availability_loss_during_probe_stops_before_creating_storage(
    store, template, monkeypatch,
):
    original = Path.lstat
    preferred_parent = store.path.parents[1]

    def lstat(path):
        if path == preferred_parent:
            raise OSError(0, "simulated bad network path", str(path), 53)
        return original(path)

    def probe(*args):
        result = preferences.assess_native_default(*args)
        monkeypatch.setattr(Path, "lstat", lstat)
        return result

    store._probe = probe
    assert_error("configuration_unreadable", lambda: update(store, template))
    with pytest.raises(FileNotFoundError):
        original(preferred_parent)


def test_unrelated_values_and_per_entry_diagnostics_survive_set_remove(store, template):
    seed(store, b"""schema_version = 1
datum = 2026-03-03T19:00:00+02:00
long_number = -9223372036854775808
negative_zero = -0.0
missing_measure = -nan
other = "Windows \\u007f"
[[extension]]
items = [{ "literal.key" = true }, 12:45:59]
[template_preferences]
part = true
assembly = 'C:\\Templates\\incorrect.dft'
sheet_metal = 'relative.psm'
weldment = 'C:\\unknown.pwd'
""")
    before = tomllib.loads(store.path.read_text(encoding="utf-8"))
    assert store.inspect()["preferences"] == {
        "part": {"state": "invalid", "reason": "invalid_value_type"},
        "assembly": {"state": "invalid", "reason": "template_type_mismatch"},
        "sheet_metal": {"state": "invalid", "reason": "invalid_template_path"},
        "draft": {"state": "unset"},
    }
    changed = update(store, template)
    assert changed["status"] == "updated"
    assert changed["previous"] == {"state": "invalid", "reason": "invalid_value_type"}
    assert changed["preferences"]["part"]["path"] == template
    assert update(store, template)["status"] == "unchanged"
    removed = store.update(
        action="remove", target_type="part", confirm=True, expected_revision=changed["revision"]
    )
    assert removed["preferences"]["part"] == {"state": "unset"}
    before["template_preferences"].pop("part")
    after = tomllib.loads(store.path.read_text(encoding="utf-8"))
    assert {k: preferences._toml_value(v) for k, v in after.items()} == {
        k: preferences._toml_value(v) for k, v in before.items()
    }


def test_profiles_and_channels_scope_revisions(store, template, tmp_path):
    dev = store.inspect()["revision"]
    stable = TemplatePreferenceStore(
        "stable", profile=lambda: (tmp_path / "profile", "fake-sid")
    )
    (tmp_path / "other").mkdir()
    other_user = TemplatePreferenceStore(
        "development", profile=lambda: (tmp_path / "other", "other-sid")
    )
    same_path_other_sid = TemplatePreferenceStore(
        "development", profile=lambda: (tmp_path / "profile", "other-sid")
    )
    for isolated in (stable, other_user, same_path_other_sid):
        assert isolated.inspect()["revision"] != dev
        assert_error(
            "preference_conflict",
            lambda isolated=isolated: update(isolated, template, expected_revision=dev),
        )
        assert not isolated.path.parent.exists()
    update(store, template)
    assert stable.inspect()["preferences"]["part"] == {"state": "unset"}
    assert other_user.inspect()["preferences"]["part"] == {"state": "unset"}
    # Identical on-disk bytes also have distinct revision tokens.
    seed(stable, store.path.read_bytes())
    assert store.inspect()["revision"] != stable.inspect()["revision"]


def test_location_and_channel_validation(tmp_path):
    def faulty_profile():
        raise OSError("fixture resolution failed")

    assert_error(
        "invalid_channel", lambda: TemplatePreferenceStore("preview", profile=faulty_profile)
    )
    assert_error(
        "profile_unavailable", lambda: TemplatePreferenceStore("stable", profile=faulty_profile)
    )
    assert_error(
        "profile_unavailable",
        lambda: TemplatePreferenceStore("stable", profile=lambda: (Path("relative"), "SID")),
    )
    assert not list(tmp_path.iterdir())


def test_reparse_location_and_hard_link_refused(store, tmp_path, monkeypatch):
    seed(store, b"schema_version=1\n")
    external = tmp_path / "linked.toml"
    os.link(store.path, external)
    assert_error("unsafe_location", store.inspect)
    external.unlink()
    original = Path.lstat

    def junction(path):
        if path == store.path.parent:
            return SimpleNamespace(st_file_attributes=0x400)
        return original(path)

    monkeypatch.setattr(Path, "lstat", junction)
    assert_error("unsafe_location", store.inspect)


def test_linked_lock_refused_without_changing_configuration(store, template, tmp_path):
    seed(store, b"schema_version=1\n")
    other_file = tmp_path / "outside-lock"
    other_file.write_bytes(b"untouched")
    os.link(other_file, store.path.with_suffix(".lock"))
    assert_error("unsafe_location", lambda: update(store, template))
    assert store.path.read_bytes() == b"schema_version=1\n"
    assert other_file.read_bytes() == b"untouched"
    assert not list(store.path.parent.glob("*.tmp"))


def test_stale_revision_and_two_writers(store, template):
    revision = store.inspect()["revision"]
    barrier = Barrier(2, timeout=5)

    def probe(*args):
        barrier.wait()
        return preferences.assess_native_default(*args)

    store._probe = probe

    def write():
        try:
            return update(store, template, expected_revision=revision)["status"]
        except PreferenceError as exc:
            return exc.reason

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.submit(write), executor.submit(write)
        assert sorted((first.result(), second.result())) == ["preference_conflict", "updated"]
    assert_error("preference_conflict", lambda: update(store, template, expected_revision=revision))


def test_interprocess_timeout_and_release_after_exit(store, template):
    seed(store, b"schema_version = 1\n")
    store._lock_timeout = 0.05
    script = (
        "import msvcrt,sys; f=open(sys.argv[1],'a+b'); f.seek(0);"
        "msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);"
        "print('locked',flush=True); sys.stdin.readline()"
    )
    with subprocess.Popen(
        [sys.executable, "-c", script, str(store.path.with_suffix(".lock"))],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as child:
        try:
            assert child.stdout.readline().strip() == "locked"
            assert_error("lock_timeout", lambda: update(store, template))
            assert store.inspect()["preferences"]["part"] == {"state": "unset"}
        finally:
            child.kill()
            child.wait(timeout=5)
    assert update(store, template)["status"] == "updated"
    assert store.path.with_suffix(".lock").is_file()


def test_probe_is_outside_lock_and_concurrent_reader_sees_old_complete_file(
    store, template, monkeypatch,
):
    seed(store, b"schema_version = 1\n")
    before = store.inspect()
    real_replace = os.replace

    def probe(*args):
        with preferences._exclusive_lock(store.path.with_suffix(".lock"), 0):
            pass
        return preferences.assess_native_default(*args)

    def replace(src, dst):
        assert store.inspect() == before
        data = tomllib.loads(src.read_text(encoding="utf-8"))
        assert data["template_preferences"]["part"] == template
        real_replace(src, dst)

    store._probe = probe
    monkeypatch.setattr(os, "replace", replace)
    result = update(store, template)
    assert store.inspect()["revision"] == result["revision"]


@pytest.mark.parametrize("after_replace", [False, True])
def test_replace_failure_and_uncertain_completion(store, template, monkeypatch, after_replace):
    seed(store, b"schema_version = 1\n")
    before = store.inspect()["revision"]
    real_replace = os.replace

    def failed_replace(src, dst):
        if after_replace:
            real_replace(src, dst)
        raise OSError("simulated replacement failure")

    monkeypatch.setattr(os, "replace", failed_replace)
    reason = "completion_uncertain" if after_replace else "write_failed"
    error = assert_error(reason, lambda: update(store, template))
    assert not list(store.path.parent.glob("*.tmp"))
    seen = store.inspect()["revision"]
    if after_replace:
        assert error.revision == seen != before
    else:
        assert seen == before


def test_failed_post_replace_observation_returns_unknown_revision(store, template, monkeypatch):
    monkeypatch.setattr(store, "_observe_revision", lambda: None)
    error = assert_error("completion_uncertain", lambda: update(store, template))
    assert error.revision is None
    assert store.inspect()["preferences"]["part"]["path"] == template
    assert not list(store.path.parent.glob("*.tmp"))


def test_external_edit_before_replace_is_detected(store, template, monkeypatch):
    seed(store, b"schema_version = 1\n")
    real_sync = os.fsync
    edited = b"schema_version = 1\nexternal = true\n"

    def interfering_sync(fd):
        real_sync(fd)
        store.path.write_bytes(edited)

    monkeypatch.setattr(os, "fsync", interfering_sync)
    assert_error("preference_conflict", lambda: update(store, template))
    assert store.path.read_bytes() == edited
    assert not list(store.path.parent.glob("*.tmp"))


def test_fixture_service_imports_no_com(tmp_path):
    script = (
        "import sys; from pathlib import Path; "
        "from solidedge_mcp.backends.template_preferences import TemplatePreferenceStore; "
        "store=TemplatePreferenceStore('stable',profile=lambda:(Path(sys.argv[1]),'fixture')); "
        "assert store.inspect()['channel']=='stable'; "
        "assert not {'pythoncom','win32com','win32com.client'}.intersection(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", script, str(tmp_path)], check=True, timeout=10)
