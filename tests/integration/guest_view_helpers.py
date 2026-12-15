"""Expected guest representation of device views (M-04), shared by the REST and realtime tests.

A guest keeps every public device field and loses only the door-lock and occupancy readings.
Members and owners keep the full view. Helper module, not a test module (no ``test_`` prefix).
"""

PRIVATE_KINDS = frozenset({"lock", "occupancy"})


def assert_guest_view(guest_devices: list[dict], full_devices: list[dict]) -> None:
    """``guest_devices`` must be ``full_devices`` with private readings removed, nothing else."""
    assert [d["id"] for d in guest_devices] == [d["id"] for d in full_devices]
    for guest, full in zip(guest_devices, full_devices, strict=True):
        for field in ("name", "type", "room_id", "placement", "connectivity", "gateway"):
            assert guest[field] == full[field], (field, guest["id"])
        assert all(c["kind"] not in PRIVATE_KINDS for c in guest["capabilities"]), guest["id"]
        public = [c for c in full["capabilities"] if c["kind"] not in PRIVATE_KINDS]
        assert guest["capabilities"] == public, guest["id"]
        if len(public) != len(full["capabilities"]):
            assert guest["last_seen"] is None, guest["id"]
        else:
            assert guest["last_seen"] == full["last_seen"], guest["id"]
