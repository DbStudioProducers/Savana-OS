from __future__ import annotations

import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/share/savana"
sys.path.insert(0, str(MODULE_DIR))

from savana_ecosystem_adapter import (
    AdapterError,
    AuthenticatedOSPrincipal,
    SavanaOSReadOnlyAdapter,
)


class FakeProvider:
    def status(self):
        return {"kernel": "test-kernel", "uptime_seconds": 10}

    def network_status(self):
        return {"connected": True}

    def storage_status(self):
        return {"free_bytes": 1000}

    def hardware_inventory(self):
        return {"architecture": "x86_64"}


def request(operation="os.status.read", **overrides):
    value = {
        "protocol_version": 1,
        "request_id": "request-001",
        "operation": operation,
        "issued_at_ms": 1000,
        "expires_at_ms": 20_000,
    }
    value.update(overrides)
    return value


def principal(scopes=None):
    return AuthenticatedOSPrincipal(
        "device-001", frozenset(scopes or {"os.status.read"})
    )


class OSAdapterTests(unittest.TestCase):
    def test_read_only_status_requires_explicit_scope(self):
        adapter = SavanaOSReadOnlyAdapter(FakeProvider())
        response = adapter.handle(request(), principal(), now_ms=2000)
        self.assertEqual(response["device_id"], "device-001")
        self.assertEqual(response["data"]["kernel"], "test-kernel")

    def test_network_storage_and_hardware_are_separately_scoped(self):
        adapter = SavanaOSReadOnlyAdapter(FakeProvider())
        for operation, scope in (
            ("os.network.read", "os.network.read"),
            ("os.storage.read", "os.storage.read"),
            ("os.hardware.read", "os.hardware.read"),
        ):
            with self.subTest(operation=operation):
                with self.assertRaisesRegex(AdapterError, "scope"):
                    adapter.handle(request(operation), principal(), now_ms=2000)
                response = adapter.handle(request(operation), principal({scope}), now_ms=2000)
                self.assertEqual(response["operation"], operation)

    def test_unknown_or_mutating_operations_are_rejected(self):
        adapter = SavanaOSReadOnlyAdapter(FakeProvider())
        for operation in ("shell.execute", "os.file.delete", "os.firewall.modify", "unknown"):
            with self.subTest(operation=operation):
                with self.assertRaisesRegex(AdapterError, "operation"):
                    adapter.handle(request(operation), principal({"*"}), now_ms=2000)

    def test_expiry_skew_and_schema_are_enforced(self):
        adapter = SavanaOSReadOnlyAdapter(FakeProvider())
        with self.assertRaisesRegex(AdapterError, "expired"):
            adapter.handle(request(expires_at_ms=2000), principal(), now_ms=2000)
        with self.assertRaisesRegex(AdapterError, "time"):
            adapter.handle(request(issued_at_ms=40_000), principal(), now_ms=1000)
        with self.assertRaisesRegex(AdapterError, "schema"):
            adapter.handle({**request(), "extra": True}, principal(), now_ms=2000)

    def test_provider_failure_and_oversized_output_fail_closed(self):
        class BrokenProvider(FakeProvider):
            def status(self):
                raise RuntimeError("do not expose internals")

        class HugeProvider(FakeProvider):
            def status(self):
                return {"payload": "x" * 300_000}

        with self.assertRaisesRegex(AdapterError, "unavailable"):
            SavanaOSReadOnlyAdapter(BrokenProvider()).handle(request(), principal(), now_ms=2000)
        with self.assertRaisesRegex(AdapterError, "too_large"):
            SavanaOSReadOnlyAdapter(HugeProvider()).handle(request(), principal(), now_ms=2000)

    def test_invalid_principal_is_rejected(self):
        adapter = SavanaOSReadOnlyAdapter(FakeProvider())
        with self.assertRaisesRegex(AdapterError, "principal"):
            adapter.handle(request(), object(), now_ms=2000)


if __name__ == "__main__":
    unittest.main()
