from argparse import Namespace
from pathlib import Path

from findmy_location_logger.cli import (
    DeviceSnapshot,
    append_csv,
    describe_trusted_devices,
    normalize_address,
    poll_once,
    run,
    to_snapshot,
)


def test_normalize_address_prefers_formatted_address() -> None:
    location = {
        "formattedAddress": "Via Roma 1, 00100 Roma, IT",
        "streetAddress": "ignored",
    }
    assert normalize_address(location) == "Via Roma 1, 00100 Roma, IT"


def test_normalize_address_falls_back_to_parts() -> None:
    location = {
        "streetAddress": "Via Milano 5",
        "locality": "Torino",
        "postalCode": "10100",
        "countryCode": "IT",
    }
    assert normalize_address(location) == "Via Milano 5, Torino, 10100, IT"


def test_to_snapshot_maps_fields() -> None:
    raw = {
        "name": "CarPhone 1",
        "id": "device-123",
        "location": {
            "latitude": 41.9,
            "longitude": 12.5,
            "formattedAddress": "Roma",
        },
        "batteryLevel": 0.8,
        "batteryStatus": "Charging",
    }

    snapshot = to_snapshot(raw, "2026-04-28T12:00:00+00:00")

    assert snapshot.name == "CarPhone 1"
    assert snapshot.address == "Roma"
    assert snapshot.latitude == 41.9
    assert snapshot.longitude == 12.5


def test_append_csv_writes_header_once(tmp_path: Path) -> None:
    csv_path = tmp_path / "locations.csv"
    row = DeviceSnapshot(
        timestamp_utc="2026-04-28T12:00:00+00:00",
        name="CarPhone 1",
        device_id="abc",
        latitude=45.0,
        longitude=9.0,
        address="Milano",
        battery_level=0.5,
        battery_status="NotCharging",
    )

    append_csv(csv_path, [row])
    append_csv(csv_path, [row])

    lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0].startswith("timestamp_utc,name,device_id")
    assert len(lines) == 3


def test_describe_trusted_devices_lists_indexes() -> None:
    text = describe_trusted_devices(
        [
            {"deviceName": "Haris iPhone"},
            {"phoneNumber": "+49 123"},
        ]
    )
    assert "[0] Haris iPhone" in text
    assert "[1] +49 123" in text


def test_poll_once_filters_by_device_name() -> None:
    api = Namespace(
        devices=[
            {"name": "CarPhone 1", "id": "1", "location": {"formattedAddress": "Roma"}},
            {"name": "CarPhone 2", "id": "2", "location": {"formattedAddress": "Paris"}},
        ]
    )

    snapshots = poll_once(api, name_filter={"CarPhone 2"})

    assert [snapshot.name for snapshot in snapshots] == ["CarPhone 2"]


def test_run_rejects_invalid_iterations(capsys) -> None:
    args = Namespace(
        apple_id="user@example.com",
        password="secret",
        interval_minutes=5,
        iterations=0,
        output="findmy_locations.csv",
        device_name=[],
        trusted_device_index=None,
        two_factor_code=None,
    )

    exit_code = run(args)

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "--iterations muss >= 1 sein." in captured.err
