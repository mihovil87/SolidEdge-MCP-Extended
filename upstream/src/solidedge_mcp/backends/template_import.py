"""Template-aware translation on the existing document manager's COM worker."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from .errors import com_hresult, raw_com_hresult
from .preference_startup import preference_provider_for_call
from .query._base import r8_array
from .template_resolver import TemplateResolutionError, resolve_template
from .templates import SUFFIX_TYPES, TARGETS, readable_file

if TYPE_CHECKING:
    from .documents import DocumentManager


def _input_required(reason: str, message: str, **evidence: Any) -> dict[str, Any]:
    return {
        "status": "input_required",
        "stage": "template_resolution",
        "reason": reason,
        "message": message,
        "supported_targets": [*TARGETS, "auto"],
        "template_extensions": dict(SUFFIX_TYPES),
        "import_attempted": False,
        "document_may_exist": False,
        **evidence,
    }


def _failure(
    stage: str,
    reason: str,
    message: str,
    *,
    attempted: bool = False,
    translated: bool = False,
    exc: Exception | None = None,
    **details: Any,
) -> dict[str, Any]:
    result = {
        **details,
        "status": "partial" if attempted else "error",
        "stage": stage,
        "reason": reason,
        "error": message,
        "import_attempted": attempted,
        "document_may_exist": attempted,
        "translation_succeeded": translated,
    }
    if exc is not None:
        outer = raw_com_hresult(exc)
        effective = com_hresult(exc)
        if outer is not None:
            result["hresult"] = f"0x{outer:08X}"
        if effective is not None and effective != outer:
            result["effective_hresult"] = f"0x{effective:08X}"
    return result


def _measure_step_part(doc: Any) -> dict[str, Any] | None:
    """Measure design solids using the same body properties as existing queries."""
    models = doc.Models
    solid_bounds = []
    volumes = []
    for index in range(1, models.Count + 1):
        body = models.Item(index).Body
        if body is None or not body.IsSolid:
            continue
        volume = float(body.Volume)
        minimum, maximum = body.GetRange(r8_array(3), r8_array(3))
        minimum = tuple(map(float, minimum))
        maximum = tuple(map(float, maximum))
        if (
            not math.isfinite(volume)
            or volume <= 0
            or len(minimum) != 3
            or len(maximum) != 3
            or not all(math.isfinite(value) for value in (*minimum, *maximum))
            or not all(high > low for low, high in zip(minimum, maximum))
        ):
            return None
        solid_bounds.append((minimum, maximum))
        volumes.append(volume)
    if not volumes:
        return None
    return {
        "status": "verified",
        "solid_body_count": len(volumes),
        "bounds_m": {
            "min": [min(bounds[0][axis] for bounds in solid_bounds) for axis in range(3)],
            "max": [max(bounds[1][axis] for bounds in solid_bounds) for axis in range(3)],
        },
        "volume_m3": math.fsum(volumes),
    }


def import_with_template(
    manager: DocumentManager, file_path: str, target_type: str | None, template: str | None, *,
    user_assisted: bool = False,
) -> dict[str, Any]:
    try:
        source = readable_file(file_path)
    except (OSError, ValueError, RuntimeError):
        return _failure(
            "preflight", "invalid_source",
            "Supply an absolute path to a readable, nonempty CAD file.",
        )

    app = None

    def get_application() -> Any:
        nonlocal app
        if app is None:
            try:
                app = manager.connection.get_application()
            except Exception as exc:
                raise TemplateResolutionError(
                    "application_unavailable",
                    "Solid Edge application is unavailable for template-aware import.",
                ) from exc
        return app

    def lookup_default(code: int) -> Any:
        return manager.connection._read_default_template_path(get_application(), code)

    try:
        selection = resolve_template(
            "import", target_type, template,
            preference_provider=preference_provider_for_call(manager.preference_provider),
            native_default_lookup=lookup_default,
            user_assisted=user_assisted,
        )
    except TemplateResolutionError as exc:
        if exc.required_input is not None:
            return _input_required(exc.reason, str(exc), **exc.evidence)
        native_error = exc.__cause__ if exc.reason in {
            "application_unavailable", "default_lookup_failed",
        } else None
        return _failure(exc.stage, exc.reason, str(exc), exc=native_error, **exc.evidence)

    template_path = selection.path
    target_type = selection.target
    assert template_path is not None and target_type is not None
    _, type_code, type_name = TARGETS[target_type]
    if source == template_path:
        return _failure(
            "preflight", "source_is_template", "Choose a source file distinct from the template.",
            template_selection=selection.metadata(),
        )
    try:
        app = get_application()
    except TemplateResolutionError as exc:
        return _failure(
            exc.stage, exc.reason, str(exc), exc=exc.__cause__,
            template_selection=selection.metadata(),
        )

    template_source = {
        "native_application_default": "application_default",
        "user_assisted": "explicit",
    }.get(selection.source, selection.source)
    details = {
        "path": str(source),
        "template": str(template_path),
        "template_source": template_source,
        "target_type": target_type,
        "template_selection": selection.metadata(attempted=True),
    }
    attempted = False
    try:
        documents = app.Documents
        attempted = True
        doc = manager._open_with_template(documents, str(source), str(template_path))
    except Exception as exc:
        if attempted:
            manager.on_connection_lost()
        return _failure(
            "translation", "open_with_template_failed",
            "Solid Edge template-aware translation failed. Inspect document state before resuming.",
            attempted=attempted, exc=exc,
            template_selection=selection.metadata(attempted=attempted),
        )
    if doc is None:
        manager.on_connection_lost()
        return _failure(
            "translation", "document_not_returned",
            "Solid Edge returned no document. Inspect document state before resuming.",
            attempted=True, template_selection=selection.metadata(attempted=True),
        )

    manager.active_document = doc
    try:
        manager._clear_sketch_state()
        name = doc.Name
        actual_type = doc.Type
        current = app.ActiveDocument
        if not name or current is None or not manager._same_document(doc, current):
            manager.active_document = current
            return _failure(
                "document_information", "identity_unconfirmed",
                "The translated document could not be confirmed as the active document.",
                attempted=True, translated=True, **details,
            )
    except Exception as exc:
        return _failure(
            "document_information", "document_readback_failed",
            "Translation returned a document but information readback failed.",
            attempted=True, translated=True, exc=exc, **details,
        )
    if actual_type != type_code:
        return _failure(
            "document_information", "unexpected_document_type",
            "Translated document type differs from the requested type.",
            attempted=True, translated=True, name=name, actual_type_code=actual_type, **details,
        )
    details.update(name=name, type=type_name)
    verification = {"status": "not_performed", "reason": "geometry_check_scoped_to_step_part"}
    if target_type == "part" and source.suffix.lower() in {".step", ".stp"}:
        try:
            verification = _measure_step_part(doc)
        except Exception as exc:
            return _failure(
                "verification", "geometry_readback_failed",
                "Translation succeeded but STEP Part geometry readback failed.",
                attempted=True, translated=True, exc=exc, **details,
            )
        if verification is None:
            return _failure(
                "verification", "solid_geometry_unconfirmed",
                "Translation succeeded but measurable STEP Part solid geometry was not confirmed.",
                attempted=True, translated=True, **details,
            )

    details["template_selection"] = selection.metadata(attempted=True, verified=True)
    return {
        "status": "imported",
        "import_attempted": True,
        "document_may_exist": True,
        "translation_succeeded": True,
        "verification": verification,
        **details,
    }
