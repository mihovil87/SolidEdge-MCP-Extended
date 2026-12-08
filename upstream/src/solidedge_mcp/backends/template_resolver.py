"""Resolve one template selection without creating or importing a document."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from .template_preferences import PreferenceError
from .templates import (
    SUFFIX_TYPES,
    TARGETS,
    assess_native_default,
    check_storage_signature,
    creation_template,
    readable_file,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


class PreferenceProvider(Protocol):
    """Provide unset, configured or invalid entries. Raise when storage is unavailable."""

    def inspect(self) -> Mapping[str, Any]: ...


@dataclass(frozen=True, slots=True)
class TemplateSelection:
    target: str | None
    source: str
    path: Path | None = None
    file_compatibility: str = "not_checked"
    native_lookup_attempted: bool = False

    def metadata(self, *, attempted: bool = False, verified: bool = False) -> dict[str, Any]:
        native_use = "unconfirmed" if attempted else "not_attempted"
        if verified:
            native_use = "result_verified"
        return {
            "source": self.source,
            "target_type": self.target,
            "selected_path": str(self.path) if self.path is not None else None,
            "effective_path": None,
            "file_compatibility": self.file_compatibility,
            "native_lookup_attempted": self.native_lookup_attempted,
            "native_use": native_use,
        }


class TemplateResolutionError(Exception):
    def __init__(
        self, reason: str, message: str, *, stage: str = "template_resolution",
        selection: TemplateSelection | None = None,
        required_input: dict[str, Any] | None = None, **evidence: Any,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.stage = stage
        self.required_input = required_input
        self.evidence = evidence
        if required_input is not None:
            self.evidence["required_input"] = required_input
        self.evidence["native_lookup_attempted"] = bool(
            selection and selection.native_lookup_attempted
        )
        if selection is not None:
            self.evidence["template_selection"] = selection.metadata()


def _explicit_selection(
    operation: Literal["create", "import"], target: str | None, template: str, source: str,
) -> TemplateSelection:
    if operation == "create":
        assert target is not None
        suffix, _, _ = TARGETS[target]
        try:
            path = creation_template(template, suffix)
        except FileNotFoundError as exc:
            raise TemplateResolutionError(
                "template_not_found", f"Template not found: {template}. Nothing was created.",
                stage="preflight",
                selection=TemplateSelection(target, source, file_compatibility="unavailable"),
            ) from exc
        except (OSError, ValueError, RuntimeError) as exc:
            compatibility = "unavailable" if isinstance(exc, OSError) else "incompatible"
            raise TemplateResolutionError(
                "invalid_template", f"Supply a readable, nonempty native {suffix} template.",
                stage="preflight", detail=str(exc),
                selection=TemplateSelection(target, source, file_compatibility=compatibility),
            ) from exc
        return TemplateSelection(target, source, path, "compatible")

    expected = {"any_of": [{"template": "absolute compatible native template path"}]}
    requested = None if target == "auto" else target
    try:
        path = readable_file(template)
    except (OSError, ValueError, RuntimeError) as exc:
        compatibility = "unavailable" if isinstance(exc, OSError) else "incompatible"
        raise TemplateResolutionError(
            "invalid_template",
            "Supply the absolute path to a readable, nonempty installed template.",
            required_input=expected,
            selection=TemplateSelection(requested, source, file_compatibility=compatibility),
        ) from exc
    inferred = SUFFIX_TYPES.get(path.suffix.lower())
    if inferred is None:
        raise TemplateResolutionError(
            "unsupported_template",
            "Choose an installed template with a supported native extension.",
            required_input=expected,
            selection=TemplateSelection(requested, source, file_compatibility="incompatible"),
        )
    if requested is not None and requested != inferred:
        raise TemplateResolutionError(
            "target_template_conflict", "Choose a template that matches the requested native type.",
            requested_target=target, template_target=inferred, required_input=expected,
            selection=TemplateSelection(requested, source, file_compatibility="incompatible"),
        )
    return TemplateSelection(inferred, source, path, "compatible")


def _invalid_preference(target: str, reason: str, compatibility: str) -> TemplateResolutionError:
    return TemplateResolutionError(
        "invalid_stored_preference",
        "Supply a one-time compatible template or approve a preference replacement or removal.",
        requested_target=target, resolution_reason=reason,
        selection=TemplateSelection(
            target, "mcp_user_preference", file_compatibility=compatibility,
        ),
    )


def _file_compatibility(reason: str) -> str:
    return "unavailable" if reason.endswith(("_unavailable", "_missing")) else "incompatible"


def _preference_selection(
    provider: PreferenceProvider, operation: Literal["create", "import"], target: str,
) -> TemplateSelection | None:
    try:
        entry = provider.inspect()["preferences"][target]
        if not isinstance(entry, Mapping) or entry.get("state") not in (
            "unset", "invalid", "configured"
        ):
            raise ValueError("Invalid preference snapshot.")
    except Exception as exc:
        reason = exc.reason if isinstance(exc, PreferenceError) else "provider_failed"
        raise TemplateResolutionError(
            "preference_storage_unavailable",
            "Inspect preference storage or supply a one-time compatible template.",
            requested_target=target, storage_reason=reason,
        ) from exc
    if entry["state"] == "unset":
        return None
    if entry["state"] == "invalid":
        reason = entry.get("reason")
        raise _invalid_preference(
            target, reason if isinstance(reason, str) else "invalid_value", "incompatible"
        )

    suffix, code, _ = TARGETS[target]
    path, reason, _ = assess_native_default(entry.get("path"), code, suffix)
    if path is None:
        reason = reason or "default_template_invalid_path"
        raise _invalid_preference(
            target, reason.removeprefix("default_"), _file_compatibility(reason)
        )
    if operation == "create":
        try:
            check_storage_signature(path)
        except (OSError, ValueError) as exc:
            unavailable = isinstance(exc, OSError)
            raise _invalid_preference(
                target, "template_unavailable" if unavailable else "invalid_storage_signature",
                "unavailable" if unavailable else "incompatible",
            ) from exc
    return TemplateSelection(target, "mcp_user_preference", path, "compatible")


def resolve_template(
    operation: Literal["create", "import"],
    target: str | None,
    template: str | None,
    *,
    preference_provider: PreferenceProvider | None = None,
    native_default_lookup: Callable[[int], Any] | None = None,
    user_assisted: bool = False,
) -> TemplateSelection:
    """A missing provider means intentional legacy mode, never initialization failure."""
    invalid_target = target not in TARGETS and (
        operation == "create" or target not in (None, "auto")
    )
    if invalid_target:
        raise TemplateResolutionError(
            "unsupported_target", "Choose a supported native document type.",
            required_input={"any_of": [{"target_type": list(TARGETS)}]},
        )
    if template is not None:
        source = "user_assisted" if user_assisted else "explicit"
        return _explicit_selection(operation, target, template, source)
    if target in (None, "auto"):
        raise TemplateResolutionError(
            "target_or_template_required",
            "Which native document type and template standard should be used? "
            "Supply a verified installed template, or choose a type if its default is suitable.",
            required_input={"any_of": [
                {"target_type": list(TARGETS)},
                {"template": "absolute compatible native template path"},
            ]},
        )
    # Only an absent selection advances to the next layer. Future providers
    # can join this preference stage without altering operation execution.
    if preference_provider is not None:
        selected = _preference_selection(preference_provider, operation, target)
        if selected is not None:
            return selected
    if operation == "create":
        return TemplateSelection(target, "native_progid_only")

    suffix, code, _ = TARGETS[target]
    required = {"any_of": [{"template": f"absolute compatible {suffix} path"}]}
    if native_default_lookup is None:
        raise TemplateResolutionError(
            "default_template_unresolved",
            "Supply a verified installed template for the requested native type.",
            requested_target=target, resolution_reason="default_lookup_not_available",
            required_input=required,
        )
    try:
        default = native_default_lookup(code)
    except TemplateResolutionError:
        # The workflow may fail to acquire an application before calling the getter.
        raise
    except Exception as exc:
        raise TemplateResolutionError(
            "default_lookup_failed", "Solid Edge default template lookup failed.",
            doc_type=code, native_lookup_succeeded=False,
            selection=TemplateSelection(
                target, "native_application_default", native_lookup_attempted=True,
            ),
        ) from exc
    path, reason, evidence = assess_native_default(default, code, suffix)
    if reason is not None:
        raise TemplateResolutionError(
            "default_template_unresolved",
            "Supply a verified installed template for the requested native type.",
            requested_target=target, resolution_reason=reason, required_input=required,
            selection=TemplateSelection(
                target, "native_application_default",
                file_compatibility=_file_compatibility(reason),
                native_lookup_attempted=True,
            ),
            **evidence,
        )
    return TemplateSelection(target, "native_application_default", path, "compatible", True)
