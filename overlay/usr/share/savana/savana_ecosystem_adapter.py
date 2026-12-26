"""Read-only Savana OS service boundary for future authenticated Connect adapters.

This module is not a network listener and does not execute shell commands. The
principal and scopes must be supplied by a trusted local Connect/AI boundary.
Only bounded read-only system snapshots are exposed.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
from typing import Any, Protocol

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_DEVICE_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
MAX_REQUEST_TTL_MS = 60_000
MAX_CLOCK_SKEW_MS = 30_000
MAX_RESPONSE_BYTES = 256 * 1024

_OPERATIONS = {
    "os.status.read": ("os.status.read", "status"),
    "os.network.read": ("os.network.read", "network_status"),
    "os.storage.read": ("os.storage.read", "storage_status"),
    "os.hardware.read": ("os.hardware.read", "hardware_inventory"),
}


class AdapterError(PermissionError):
    """Read-only OS adapter rejected the request."""


@dataclass(frozen=True)
class AuthenticatedOSPrincipal:
    device_id: str
    scopes: frozenset[str]


class OSDataProvider(Protocol):
    def status(self) -> dict[str, Any]: ...
    def network_status(self) -> dict[str, Any]: ...
    def storage_status(self) -> dict[str, Any]: ...
    def hardware_inventory(self) -> dict[str, Any]: ...


class SavanaOSReadOnlyAdapter:
    """Expose explicitly authorized read-only OS snapshots."""

    def __init__(self, provider: OSDataProvider) -> None:
        for name in ("status", "network_status", "storage_status", "hardware_inventory"):
            if not callable(getattr(provider, name, None)):
                raise ValueError(f"OS data provider is missing {name}")
        self._provider = provider

    def handle(
        self,
        request: dict[str, Any],
        principal: AuthenticatedOSPrincipal,
        *,
        now_ms: int,
    ) -> dict[str, Any]:
        if not isinstance(principal, AuthenticatedOSPrincipal):
            raise AdapterError("authenticated_connect_principal_required")
        if not isinstance(principal.device_id, str) or not _DEVICE_ID.fullmatch(principal.device_id):
            raise AdapterError("invalid_device_identity")
        if not isinstance(principal.scopes, frozenset):
            raise AdapterError("invalid_principal_scopes")
        if not isinstance(request, dict) or set(request) != {
            "protocol_version", "request_id", "operation", "issued_at_ms", "expires_at_ms"
        }:
            raise AdapterError("invalid_request_schema")
        if request["protocol_version"] != 1 or isinstance(request["protocol_version"], bool):
            raise AdapterError("unsupported_protocol_version")
        request_id = request["request_id"]
        if not isinstance(request_id, str) or not _REQUEST_ID.fullmatch(request_id):
            raise AdapterError("invalid_request_id")
        operation = request["operation"]
        if not isinstance(operation, str) or operation not in _OPERATIONS:
            raise AdapterError("operation_not_supported")
        scope, provider_method = _OPERATIONS[operation]
        if scope not in principal.scopes:
            raise AdapterError("required_scope_not_granted")

        issued, expires = request["issued_at_ms"], request["expires_at_ms"]
        if any(isinstance(value, bool) or not isinstance(value, int) for value in (issued, expires, now_ms)):
            raise AdapterError("invalid_request_time")
        if (
            issued < 0
            or expires <= issued
            or expires - issued > MAX_REQUEST_TTL_MS
            or issued > now_ms + MAX_CLOCK_SKEW_MS
            or expires <= now_ms
        ):
            raise AdapterError("request_expired_or_time_invalid")

        try:
            data = getattr(self._provider, provider_method)()
            if not isinstance(data, dict):
                raise AdapterError("provider_invalid_response")
            response = {
                "protocol_version": 1,
                "request_id": request_id,
                "device_id": principal.device_id,
                "operation": operation,
                "generated_at_ms": now_ms,
                "data": data,
            }
            encoded = json.dumps(
                response, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
            if len(encoded) > MAX_RESPONSE_BYTES:
                raise AdapterError("provider_response_too_large")
            return response
        except AdapterError:
            raise
        except (TypeError, ValueError, OverflowError):
            raise AdapterError("provider_invalid_response") from None
        except Exception:
            raise AdapterError("provider_unavailable") from None
