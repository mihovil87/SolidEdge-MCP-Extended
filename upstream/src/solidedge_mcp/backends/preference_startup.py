"""Provision and scope the preference provider without initializing COM."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from typing import TYPE_CHECKING, Any, ParamSpec, TypeVar

from .template_preferences import PreferenceError, TemplatePreferenceStore
from .template_resolver import PreferenceProvider

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

CHANNEL_ENV = "SOLIDEDGE_MCP_TEMPLATE_CHANNEL"
_call_provider: ContextVar[PreferenceProvider | None] = ContextVar(
    "template_preference_provider", default=None
)
P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True, slots=True)
class UnavailablePreferenceProvider:
    reason: str
    diagnostic: str
    channel: str | None = None

    def inspect(self) -> Mapping[str, Any]:
        raise PreferenceError(self.reason, self.diagnostic)


def provision_preferences(
    channel: str | None,
    *,
    factory: Callable[[str], PreferenceProvider] = TemplatePreferenceStore,
) -> PreferenceProvider | None:
    """Only omitted provisioning produces the legacy sentinel."""
    if channel is None:
        return None
    configured_channel = channel if channel in ("stable", "development") else None
    try:
        provider = factory(channel)
        if provider is not None:
            return provider
        return UnavailablePreferenceProvider(
            "provisioning_failed", "Preference provisioning returned no service.",
            configured_channel,
        )
    except PreferenceError as exc:
        return UnavailablePreferenceProvider(exc.reason, str(exc), configured_channel)
    except Exception:
        return UnavailablePreferenceProvider(
            "provisioning_failed", "The template preference service could not be initialized.",
            configured_channel,
        )


def preference_provider_for_call(
    fallback: PreferenceProvider | None,
) -> PreferenceProvider | None:
    bound = _call_provider.get()
    return fallback if bound is None else bound


def bind_preference_provider(
    fn: Callable[P, R], provider: PreferenceProvider | None,
) -> Callable[P, R]:
    if provider is None:
        return fn

    @wraps(fn)
    def invoke(*args: P.args, **kwargs: P.kwargs) -> R:
        # This wrapper runs inside the existing COM worker dispatch.
        token = _call_provider.set(provider)
        try:
            return fn(*args, **kwargs)
        finally:
            _call_provider.reset(token)

    return invoke
