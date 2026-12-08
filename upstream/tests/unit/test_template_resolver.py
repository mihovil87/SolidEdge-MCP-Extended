"""MAINT-03c resolver tests with no native document execution."""

import sys
from unittest.mock import Mock

import pytest

from solidedge_mcp.backends.template_preferences import PreferenceError, TemplatePreferenceStore
from solidedge_mcp.backends.template_resolver import TemplateResolutionError, resolve_template

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows template paths")
NATIVE_HEADER = bytes.fromhex("D0 CF 11 E0 A1 B1 1A E1")


@pytest.fixture
def paths(tmp_path):
    explicit = tmp_path / "explicit.par"
    stored = tmp_path / "managed.par"
    for path in (explicit, stored):
        path.write_bytes(NATIVE_HEADER)
    return explicit, stored


def provider_for(entry):
    return Mock(**{"inspect.return_value": {"preferences": {"part": entry}}})


@pytest.mark.parametrize("operation", ["create", "import"])
@pytest.mark.parametrize("state", ["configured", "configuration_corrupt", "profile_unavailable"])
def test_explicit_overrides_or_bypasses_provider(paths, operation, state):
    explicit, stored = paths
    provider = provider_for({"state": "configured", "path": str(stored)})
    if state != "configured":
        provider.inspect.side_effect = PreferenceError(state, "fixture unavailable")
    default = Mock()
    selection = resolve_template(
        operation, "part", str(explicit), preference_provider=provider,
        native_default_lookup=default,
    )
    assert selection.path == explicit.resolve()
    assert selection.source == "explicit"
    provider.inspect.assert_not_called()
    default.assert_not_called()


@pytest.mark.parametrize("operation", ["create", "import"])
def test_invalid_explicit_never_reads_provider(paths, operation):
    explicit, stored = paths
    provider = provider_for({"state": "configured", "path": str(stored)})
    default = Mock()
    explicit.unlink()
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template(
            operation, "part", str(explicit), preference_provider=provider,
            native_default_lookup=default,
        )
    assert caught.value.evidence["template_selection"]["source"] == "explicit"
    provider.inspect.assert_not_called()
    default.assert_not_called()


@pytest.mark.parametrize("operation", ["create", "import"])
@pytest.mark.parametrize("state", ["invalid", "stale", "unavailable", "bad_snapshot"])
def test_unusable_preferences_block_fallback(paths, operation, state):
    _, stored = paths
    provider = provider_for({"state": "configured", "path": str(stored)})
    expected = "invalid_stored_preference"
    if state == "invalid":
        provider = provider_for({"state": "invalid", "reason": "template_type_mismatch"})
    elif state == "stale":
        stored.unlink()
    elif state == "unavailable":
        provider.inspect.side_effect = PreferenceError("configuration_unreadable", "fixture")
        expected = "preference_storage_unavailable"
    else:
        provider.inspect.return_value = {"preferences": {}}
        expected = "preference_storage_unavailable"
    default = Mock()
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template(
            operation, "part", None, preference_provider=provider, native_default_lookup=default
        )
    assert caught.value.reason == expected
    assert caught.value.evidence["native_lookup_attempted"] is False
    default.assert_not_called()


def test_auto_without_explicit_template_does_not_infer_from_preferences(paths):
    provider = provider_for({"state": "configured", "path": str(paths[1])})
    default = Mock()
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template(
            "import", "auto", None, preference_provider=provider, native_default_lookup=default
        )
    assert caught.value.reason == "target_or_template_required"
    assert caught.value.required_input == {"any_of": [
        {"target_type": ["part", "assembly", "sheet_metal", "draft"]},
        {"template": "absolute compatible native template path"},
    ]}
    provider.inspect.assert_not_called()
    default.assert_not_called()


def test_preview_selection_and_native_lookup_attempt_are_independent(paths):
    default = Mock(return_value=str(paths[0]))
    selection = resolve_template("import", "part", None, native_default_lookup=default)
    default.assert_called_once_with(1)
    assert selection.metadata() == {
        "target_type": "part", "source": "native_application_default",
        "selected_path": str(paths[0].resolve()), "effective_path": None,
        "file_compatibility": "compatible", "native_lookup_attempted": True,
        "native_use": "not_attempted",
    }


def test_preview_without_native_lookup_requests_template():
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template("import", "draft", None)
    issue = caught.value
    assert issue.reason == "default_template_unresolved"
    assert issue.evidence["native_lookup_attempted"] is False
    assert issue.required_input == {"any_of": [{"template": "absolute compatible .dft path"}]}


def test_user_assisted_is_explicit_priority_without_persistence(paths):
    provider = Mock()
    selected = resolve_template(
        "import", "auto", str(paths[0]), preference_provider=provider, user_assisted=True,
    )
    assert selected.source == "user_assisted"
    assert selected.target == "part"
    assert selected.path == paths[0].resolve()
    assert selected.metadata()["native_use"] == "not_attempted"
    assert not provider.mock_calls


def test_fixture_preference_store_revalidates_per_operation(tmp_path, paths):
    profile = tmp_path / "profile"
    profile.mkdir()
    store = TemplatePreferenceStore("development", profile=lambda: (profile, "fixture-sid"))
    template = paths[1]
    saved = store.update(
        action="set", target_type="part", template=str(template), confirm=True,
        expected_revision=store.inspect()["revision"],
    )
    assert resolve_template("create", "part", None, preference_provider=store).path == template
    template.write_bytes(b"readable content without native compound storage header")
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template("create", "part", None, preference_provider=store)
    assert caught.value.evidence["resolution_reason"] == "invalid_storage_signature"
    assert resolve_template("import", "part", None, preference_provider=store).path == template
    assert store.inspect()["revision"] == saved["revision"]


def test_fixture_corrupt_preferences_are_bypassed_only_for_explicit_selection(tmp_path, paths):
    store = TemplatePreferenceStore("development", profile=lambda: (tmp_path, "fixture-sid"))
    store.path.parent.mkdir(parents=True)
    corrupt = b"invalid [ TOML"
    store.path.write_bytes(corrupt)
    selection = resolve_template("create", "part", str(paths[0]), preference_provider=store)
    assert selection.path == paths[0]
    with pytest.raises(TemplateResolutionError) as caught:
        resolve_template("create", "part", None, preference_provider=store)
    assert caught.value.evidence["storage_reason"] == "configuration_corrupt"
    assert store.path.read_bytes() == corrupt
    assert list(store.path.parent.iterdir()) == [store.path]
