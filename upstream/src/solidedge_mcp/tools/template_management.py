"""MCP template management with strict wire types and scoped execution."""

import json
from collections.abc import Callable
from typing import Any, Literal

from anyio import to_thread
from fastmcp.tools.tool import Tool, ToolResult
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator

from solidedge_mcp.backends.com_thread import com_thread
from solidedge_mcp.backends.errors import com_hresult, raw_com_hresult
from solidedge_mcp.backends.preference_startup import UnavailablePreferenceProvider
from solidedge_mcp.backends.template_discovery import DiscoveryGate, NativeTemplateDiscovery
from solidedge_mcp.backends.template_preferences import PreferenceError
from solidedge_mcp.backends.template_resolver import (
    PreferenceProvider,
    TemplateResolutionError,
    resolve_template,
)
from solidedge_mcp.managers import connection

from ._registry import JSON_MIME, tool_annotations

PREFERENCES_URI = "solidedge://templates/preferences"
Target = Literal["part", "assembly", "sheet_metal", "draft"]
Operation = Literal["create", "import"]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Mutation(_Request):
    target_type: Target
    expected_revision: str
    confirm: Literal[True]

    @field_validator("confirm", mode="before")
    @classmethod
    def require_json_true(cls, value: Any) -> Any:
        if value is not True:
            raise ValueError("Confirmation must be JSON Boolean true.")
        return value


class _SetPreference(_Mutation):
    action: Literal["set"]
    template: str


class _RemovePreference(_Mutation):
    action: Literal["remove"]


class _Preview(_Request):
    action: Literal["preview"]
    template: str | None = None
    template_selection_origin: Literal["user_assisted"] | None = None


class _CreatePreview(_Preview):
    operation: Literal["create"]
    target_type: Target


class _ImportPreview(_Preview):
    operation: Literal["import"]
    target_type: Target | Literal["auto"]


class _Discover(_Request):
    action: Literal["discover"]
    target_type: Target
    operation: Operation = "create"


class _ManagementTool(Tool):
    """Validate the decoded arguments before transferring to an ordinary worker."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    adapter: TypeAdapter[Any] = Field(exclude=True)
    handler: Callable[..., dict[str, Any]] = Field(exclude=True)

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            request = self.adapter.validate_python(arguments, strict=True)
        except ValidationError:
            return ToolResult(structured_content={
                "status": "error",
                "stage": "validation",
                "reason": "invalid_request",
                "error": "Supply the fields and JSON types declared for the selected action.",
            })
        return ToolResult(structured_content=await to_thread.run_sync(self.handler, request))


def _scope(provider: PreferenceProvider | None) -> dict[str, Any]:
    channel = getattr(provider, "channel", None)
    return {"scope": "mcp_user", "channel": channel if isinstance(channel, str) else None}


def _inspect_preferences(provider: PreferenceProvider | None) -> dict[str, Any]:
    state = {**_scope(provider), "schema_version": None, "revision": None, "preferences": {}}
    if provider is None:
        return {"status": "legacy", **state}
    try:
        snapshot = provider.inspect()
    except Exception as exc:
        status = "unavailable" if isinstance(provider, UnavailablePreferenceProvider) else "error"
        message = str(exc) if isinstance(exc, PreferenceError) else "Cannot inspect preferences."
        return {
            "status": status,
            **state,
            "reason": exc.reason if isinstance(exc, PreferenceError) else "provider_failed",
            "error": message,
        }
    return {**snapshot, "status": "ok"}


def _update(
    provider: PreferenceProvider | None, request: _SetPreference | _RemovePreference,
) -> dict[str, Any]:
    scope = _scope(provider)
    if provider is None or isinstance(provider, UnavailablePreferenceProvider):
        state = _inspect_preferences(provider)
        return {
            "status": state["status"], **scope, "stage": "preference_storage",
            "reason": state.get("reason", "legacy_mode"),
            "error": state.get("error", "This server has no provisioned preference service."),
        }
    update = getattr(provider, "update", None)
    if not callable(update):
        return {
            "status": "unavailable", **scope, "stage": "preference_storage",
            "reason": "mutation_unavailable", "error": "Preference mutation is unavailable.",
        }
    try:
        return update(**request.model_dump())
    except PreferenceError as exc:
        return {
            "status": "error", **scope, "stage": "preference_storage", "reason": exc.reason,
            "error": str(exc), "revision": exc.revision,
        }


def _cached_default(code: int) -> Any:
    attempted = False

    def read() -> Any:
        nonlocal attempted
        app = connection.get_application()
        attempted = True
        return connection._read_default_template_path(app, doc_type=code)

    try:
        return com_thread.run(read)
    except Exception as exc:
        if attempted:
            raise
        raise TemplateResolutionError(
            "application_unavailable", "An eligible cached Solid Edge connection is unavailable.",
        ) from exc


def _inspect(
    provider: PreferenceProvider | None, request: _CreatePreview | _ImportPreview | _Discover,
    discovery: NativeTemplateDiscovery,
) -> dict[str, Any]:
    evidence = {
        "operation": request.operation, "native_execution_attempted": False,
        "native_lookup_attempted": False, "native_use": "not_attempted",
    }
    if isinstance(request, _Discover):
        return {
            **evidence, "target_type": request.target_type,
            **discovery.discover(request.target_type, request.operation),
        }
    if request.operation == "import":
        evidence.update(source_validation="not_performed", translation_verification="not_performed")
    if request.template_selection_origin is not None and not request.template:
        return {
            **evidence, "status": "error", "stage": "validation",
            "reason": "template_origin_requires_explicit_template",
            "error": "Supply an explicit template path with user_assisted provenance.",
        }
    try:
        selection = resolve_template(
            request.operation, request.target_type, request.template,
            preference_provider=provider, native_default_lookup=_cached_default,
            user_assisted=request.template_selection_origin == "user_assisted",
        )
    except TemplateResolutionError as exc:
        result = {**evidence, **exc.evidence, "stage": exc.stage, "reason": exc.reason}
        if exc.required_input is not None:
            return {**result, "status": "input_required", "message": str(exc)}
        if exc.reason in {"application_unavailable", "default_lookup_failed"}:
            native = exc.__cause__
            if native is not None:
                outer = raw_com_hresult(native)
                effective = com_hresult(native)
                if outer is not None:
                    result["hresult"] = f"0x{outer:08X}"
                if effective is not None and effective != outer:
                    result["effective_hresult"] = f"0x{effective:08X}"
        return {**result, "status": "error", "error": str(exc)}
    return {
        **evidence, "status": "resolved",
        "native_lookup_attempted": selection.native_lookup_attempted,
        "template_selection": selection.metadata(),
    }


def register(
    mcp: Any, provider: PreferenceProvider | None, *, discovery_gate: DiscoveryGate | None = None,
) -> None:
    """Bind all management endpoints to this server's provider."""
    discovery = NativeTemplateDiscovery(connection, lambda fn: com_thread.run(fn), discovery_gate)

    async def preferences() -> str:
        """Inspect the MCP-managed preference entries without probing template files."""
        snapshot = await to_thread.run_sync(_inspect_preferences, provider)
        return json.dumps(snapshot)

    mcp.resource(PREFERENCES_URI, mime_type=JSON_MIME, tags={"document"})(preferences)
    mutation = TypeAdapter(_SetPreference | _RemovePreference)
    inspection = TypeAdapter(_CreatePreview | _ImportPreview | _Discover)
    mcp.add_tool(_ManagementTool(
        name="update_template_preference",
        description=(
            "Set or remove an MCP-managed user template preference. Obtain express user approval "
            "for this channel, target, action and exact path on set before sending confirm=true. "
            "Supply the revision from solidedge://templates/preferences."
        ),
        tags={"document"},
        annotations=ToolAnnotations(
            **(tool_annotations(destructive=True) | {"openWorldHint": True}),
        ),
        parameters={"type": "object", **mutation.json_schema()},
        adapter=mutation,
        handler=lambda request: _update(provider, request),
    ))
    mcp.add_tool(_ManagementTool(
        name="inspect_templates",
        description=(
            "Preview template selection without creating or importing a document. Import preview "
            "does not validate source CAD or translation results. Native discovery is disabled."
        ),
        tags={"document"},
        annotations=ToolAnnotations(
            **(tool_annotations(read_only=True) | {"openWorldHint": True}),
        ),
        parameters={"type": "object", **inspection.json_schema()},
        adapter=inspection,
        handler=lambda request: _inspect(provider, request, discovery),
    ))
