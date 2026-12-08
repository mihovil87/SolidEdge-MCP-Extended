"""Document management tools for Solid Edge MCP."""

from pathlib import Path
from typing import Any, Literal

from solidedge_mcp.backends.preference_startup import bind_preference_provider
from solidedge_mcp.backends.template_resolver import PreferenceProvider, TemplateSelection
from solidedge_mcp.backends.validation import validate_path
from solidedge_mcp.managers import doc_manager
from solidedge_mcp.tools._registry import register_tool


def _origin_error(operation: str) -> dict[str, Any]:
    return {
        "status": "error",
        "stage": "preflight",
        "reason": "template_origin_requires_explicit_template",
        "error": "Use user_assisted provenance only with an explicit template path.",
        f"{operation}_attempted": False,
        "document_may_exist": False,
    }


# === Composite: create_document ===


def create_document(
    type: Literal["part", "assembly", "sheet_metal", "draft", "weldment"] = "part",
    template: str | None = None,
    template_selection_origin: Literal["user_assisted"] | None = None,
) -> dict[str, Any]:
    """Create a new document of the given type; it becomes the active document.

    Without an explicit template, the MCP-managed preference takes precedence
    over native default creation. Weldment still requires an explicit template.
    template_selection_origin: user_assisted labels an explicit user selection
    for this operation. It does not remember the template.
    """
    if template_selection_origin is not None and (
        template_selection_origin != "user_assisted" or not template
    ):
        return _origin_error("creation")
    provenance = {"user_assisted": True} if template_selection_origin is not None else {}
    if type == "weldment" and template:
        template, err = validate_path(template, must_exist=True)
        if err:
            return err
    match type:
        case "part":
            return doc_manager.create_part(template=template, **provenance)
        case "assembly":
            return doc_manager.create_assembly(template=template, **provenance)
        case "sheet_metal":
            return doc_manager.create_sheet_metal(template=template, **provenance)
        case "draft":
            return doc_manager.create_draft(template=template, **provenance)
        case "weldment":
            result = doc_manager.create_weldment(template=template)
            if provenance and template is not None and result.get("status") == "created":
                result["template_selection"] = TemplateSelection(
                    "weldment", "user_assisted", Path(template),
                ).metadata(attempted=True)
            return result
        case _:
            return {"error": f"Unknown document type: {type}"}


# === Composite: open_document ===


def open_document(
    method: Literal["foreground", "background", "with_template", "dialog"] = "foreground",
    file_path: str = "",
    template: str = "",
    filename: str | None = None,
    dialog_title: str | None = None,
) -> dict[str, Any]:
    """Open an existing document.

    foreground/background: file_path (must exist). with_template: file_path +
    template. dialog: shows the Solid Edge open dialog (optional filename
    preset, dialog_title).
    """
    if method in ("foreground", "background", "with_template") and file_path:
        file_path, err = validate_path(file_path, must_exist=True)
        if err:
            return err
    # A template Solid Edge cannot find raises a modal dialog rather than an
    # error, and that blocks the server.
    if method == "with_template" and template:
        template, err = validate_path(template, must_exist=True)
        if err:
            return err
    match method:
        case "foreground":
            return doc_manager.open_document(file_path=file_path)
        case "background":
            return doc_manager.open_in_background(file_path=file_path)
        case "with_template":
            return doc_manager.open_with_template(file_path=file_path, template=template)
        case "dialog":
            return doc_manager.open_with_file_open_dialog(
                filename=filename, dialog_title=dialog_title
            )
        case _:
            return {"error": f"Unknown method: {method}"}


# === Composite: close_document ===


def close_document(
    scope: Literal["active", "all"] = "active",
    save: bool = True,
    discard_unsaved: bool = False,
) -> dict[str, Any]:
    """Close the active document or all documents.

    save=False discards unsaved changes. scope='all' closes every open
    document, including ones you did not create; if any has unsaved changes it
    is refused and they are named, unless discard_unsaved=true.
    """
    match scope:
        case "active":
            return doc_manager.close_document(save=save)
        case "all":
            return doc_manager.close_all_documents(save=save, discard_unsaved=discard_unsaved)
        case _:
            return {"error": f"Unknown scope: {scope}"}


# === Composite: save_document ===


def save_document(
    method: Literal["save", "copy_as"] = "save",
    file_path: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Save the active document.

    save: in place, or Save As when file_path is given.
    copy_as: write a copy to file_path (required) and keep the current file active.
    overwrite: required to replace an existing file. Without it the call is
    refused, because Solid Edge would raise a modal overwrite prompt that
    blocks the server until someone clicks it.
    """
    if file_path:
        file_path, err = validate_path(file_path, must_exist=False)
        if err:
            return err
    match method:
        case "save":
            return doc_manager.save_document(file_path=file_path, overwrite=overwrite)
        case "copy_as":
            if file_path is None:
                return {"error": "file_path is required for 'copy_as' method"}
            return doc_manager.save_copy_as(file_path=file_path, overwrite=overwrite)
        case _:
            return {"error": f"Unknown method: {method}"}


# === Composite: undo_redo ===


def undo_redo(action: Literal["undo", "redo"] = "undo") -> dict[str, Any]:
    """Undo or redo the last operation in the active document."""
    match action:
        case "undo":
            return doc_manager.undo()
        case "redo":
            return doc_manager.redo()
        case _:
            return {"error": f"Unknown action: {action}"}


# === Standalone tools ===


def activate_document(name_or_index: str | int) -> dict[str, Any]:
    """Make an open document active, by document name or 0-based index."""
    return doc_manager.activate_document(name_or_index=name_or_index)


def import_file(
    file_path: str,
    target_type: Literal["part", "assembly", "sheet_metal", "draft", "auto"] | None = None,
    template: str | None = None,
    template_selection_origin: Literal["user_assisted"] | None = None,
) -> dict[str, Any]:
    """Import foreign CAD. For STEP, pass a verified installed template, or
    specify a target type if its managed preference or native default meets
    the project standard.

    Use an absolute template path when a particular units standard is required.
    Auto needs a template and otherwise returns input_required before translation.
    Confirm ambiguous engineering intent before importing. Omitting both options
    uses legacy plain Open, which can fail on Solid Edge 2021. Never retry
    automatically after a native error. Check verification before using the result.
    template_selection_origin: user_assisted labels an explicit user selection
    for this operation. It does not remember the template.
    """
    if template_selection_origin is not None and (
        template_selection_origin != "user_assisted" or not template
    ):
        return _origin_error("import")
    if target_type is not None or template is not None:
        provenance = {"user_assisted": True} if template_selection_origin is not None else {}
        return doc_manager.import_with_template(file_path, target_type, template, **provenance)
    file_path, err = validate_path(file_path, must_exist=True)
    if err:
        return err
    return doc_manager.import_file(file_path=file_path)


# === Registration ===


def register(mcp: Any, preference_provider: PreferenceProvider | None = None) -> None:
    """Register document tools with the MCP server."""
    tags = {"document"}
    # Composite tools
    register_tool(mcp, bind_preference_provider(create_document, preference_provider), tags=tags)
    register_tool(mcp, open_document, tags=tags)
    register_tool(mcp, close_document, tags=tags, destructive=True)
    register_tool(mcp, save_document, tags=tags, idempotent=True)
    register_tool(mcp, undo_redo, tags=tags)
    # Standalone tools
    register_tool(mcp, activate_document, tags=tags, idempotent=True)
    register_tool(mcp, bind_preference_provider(import_file, preference_provider), tags=tags)
