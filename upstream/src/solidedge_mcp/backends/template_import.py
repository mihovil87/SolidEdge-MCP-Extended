"""Template-aware translation on the existing document manager's COM worker."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .constants import DocumentTypeConstants as Types
from .errors import com_hresult, raw_com_hresult
from .query._base import r8_array

if TYPE_CHECKING:
    from .documents import DocumentManager

# Native template suffixes are checked independently of the source filename.
# Type values were checked against the installed Solid Edge 2021 constant.tlb.
_TARGETS = {
    "part": (".par", Types.igPartDocument, "Part"),
    "assembly": (".asm", Types.igAssemblyDocument, "Assembly"),
    "sheet_metal": (".psm", Types.igSheetMetalDocument, "SheetMetal"),
    "draft": (".dft", Types.igDraftDocument, "Draft"),
}
_SUFFIX_TYPES = {suffix: target for target, (suffix, _, _) in _TARGETS.items()}


def _readable_file(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("absolute path required")
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("regular file required")
    with path.open("rb") as stream:
        if not stream.read(1):
            raise ValueError("nonempty file required")
    return path


def _input_required(reason: str, message: str, **evidence: Any) -> dict[str, Any]:
    return {
        "status": "input_required",
        "stage": "template_resolution",
        "reason": reason,
        "message": message,
        "supported_targets": [*_TARGETS, "auto"],
        "template_extensions": dict(_SUFFIX_TYPES),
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
    manager: DocumentManager, file_path: str, target_type: str | None, template: str | None
) -> dict[str, Any]:
    try:
        source = _readable_file(file_path)
    except (OSError, ValueError, RuntimeError):
        return _failure(
            "preflight", "invalid_source",
            "Supply an absolute path to a readable, nonempty CAD file.",
        )

    if target_type not in (None, "auto") and target_type not in _TARGETS:
        return _input_required("unsupported_target", "Choose a supported native document type.")
    if template is None and target_type in (None, "auto"):
        return _input_required(
            "target_or_template_required",
            "Which native document type and template standard should be used? "
            "Supply a verified installed template, or choose a type if its default is suitable.",
        )

    template_path = None
    if template is not None:
        try:
            template_path = _readable_file(template)
        except (OSError, ValueError, RuntimeError):
            return _input_required(
                "invalid_template", "Supply the absolute path to a readable, nonempty installed template.",
            )
        template_target = _SUFFIX_TYPES.get(template_path.suffix.lower())
        if template_target is None:
            return _input_required(
                "unsupported_template", "Choose an installed template with a supported native extension.",
            )
        if target_type not in (None, "auto", template_target):
            return _input_required(
                "target_template_conflict", "Choose a template that matches the requested native type.",
                requested_target=target_type, template_target=template_target,
            )
        target_type = template_target

    suffix, type_code, type_name = _TARGETS[target_type]
    try:
        app = manager.connection.get_application()
    except Exception as exc:
        return _failure(
            "template_resolution", "application_unavailable",
            "Solid Edge application is unavailable for template-aware import.", exc=exc,
        )

    template_source = "explicit"
    if template_path is None:
        template_source = "application_default"
        try:
            default = manager.connection._read_default_template_path(app, type_code)
        except Exception as exc:
            return _failure(
                "template_resolution", "default_lookup_failed",
                "Solid Edge default template lookup failed.", exc=exc,
            )
        try:
            template_path = _readable_file(default) if isinstance(default, str) else None
        except (OSError, ValueError, RuntimeError):
            template_path = None
        if template_path is None or template_path.suffix.lower() != suffix:
            return _input_required(
                "default_template_unresolved",
                "Supply a verified installed template for the requested native type.",
                requested_target=target_type,
            )

    if source == template_path:
        return _failure(
            "preflight", "source_is_template", "Choose a source file distinct from the template.",
        )

    details = {
        "path": str(source),
        "template": str(template_path),
        "template_source": template_source,
        "target_type": target_type,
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
        )
    if doc is None:
        manager.on_connection_lost()
        return _failure(
            "translation", "document_not_returned",
            "Solid Edge returned no document. Inspect document state before resuming.",
            attempted=True,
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

    return {
        "status": "imported",
        "import_attempted": True,
        "document_may_exist": True,
        "translation_succeeded": True,
        "verification": verification,
        **details,
    }
