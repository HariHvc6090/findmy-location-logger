from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True, slots=True)
class DeviceSnapshot:
    timestamp_utc: str
    name: str
    device_id: str
    latitude: float | None
    longitude: float | None
    address: str
    battery_level: float | None
    battery_status: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_address(location: dict[str, Any] | None) -> str:
    """Best-effort address rendering from a Find My location payload."""
    if not location:
        return "Unbekannt"

    formatted = location.get("formattedAddress")
    if isinstance(formatted, str) and formatted.strip():
        return formatted.strip()

    keys = (
        "streetAddress",
        "locality",
        "administrativeArea",
        "postalCode",
        "countryCode",
    )
    parts: list[str] = []
    for key in keys:
        value = location.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())

    return ", ".join(parts) if parts else "Unbekannt"


def to_snapshot(raw_device: dict[str, Any], timestamp: str) -> DeviceSnapshot:
    location = raw_device.get("location") or {}
    return DeviceSnapshot(
        timestamp_utc=timestamp,
        name=str(raw_device.get("name") or "Unnamed iPhone"),
        device_id=str(raw_device.get("id") or "unknown-id"),
        latitude=location.get("latitude"),
        longitude=location.get("longitude"),
        address=normalize_address(location),
        battery_level=raw_device.get("batteryLevel"),
        battery_status=str(raw_device.get("batteryStatus") or "unknown"),
    )


def append_csv(path: Path, rows: Iterable[DeviceSnapshot]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.exists()

    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if not file_exists:
            writer.writerow(
                [
                    "timestamp_utc",
                    "name",
                    "device_id",
                    "latitude",
                    "longitude",
                    "address",
                    "battery_level",
                    "battery_status",
                ]
            )
        for row in rows:
            writer.writerow(
                [
                    row.timestamp_utc,
                    row.name,
                    row.device_id,
                    row.latitude,
                    row.longitude,
                    row.address,
                    row.battery_level,
                    row.battery_status,
                ]
            )


def describe_trusted_devices(devices: list[dict[str, Any]]) -> str:
    if not devices:
        return "Keine Trusted Devices von Apple geliefert."

    lines = ["Verfuegbare Trusted Devices:"]
    for index, device in enumerate(devices):
        name = str(
            device.get("deviceName")
            or device.get("phoneNumber")
            or device.get("deviceType")
            or "Unbekanntes Geraet"
        )
        lines.append(f"  [{index}] {name}")
    return "\n".join(lines)


def authenticate(
    apple_id: str,
    password: str,
    trusted_device_index: int | None,
    two_factor_code: str | None,
) -> Any:
    try:
        from pyicloud import PyiCloudService
    except ImportError as exc:
        raise RuntimeError("pyicloud fehlt. Installiere das Projekt mit `pip install -e .`.") from exc

    try:
        api = PyiCloudService(apple_id, password)
    except Exception as exc:  # pragma: no cover - external dependency
        raise RuntimeError(f"Apple-Anmeldung fehlgeschlagen: {exc}") from exc

    if not api.requires_2fa:
        return api

    if two_factor_code:
        if not api.validate_2fa_code(two_factor_code):
            raise RuntimeError("Ungueltiger 2FA-Code.")
        if not api.is_trusted_session and not api.trust_session():
            raise RuntimeError("2FA-Code akzeptiert, Session konnte aber nicht vertraut werden.")
        return api

    devices = list(api.trusted_devices)
    if trusted_device_index is None:
        raise RuntimeError(
            "2FA aktiv. Nutze --trusted-device-index INDEX, um einen Code zu senden.\n"
            f"{describe_trusted_devices(devices)}"
        )

    try:
        device = devices[trusted_device_index]
    except IndexError as exc:
        raise RuntimeError(
            "Ungueltiger trusted-device-index.\n"
            f"{describe_trusted_devices(devices)}"
        ) from exc

    if not api.send_verification_code(device):
        raise RuntimeError("Konnte keinen Verifikationscode an das Trusted Device senden.")

    raise RuntimeError(
        "Verifikationscode gesendet. Starte den Befehl erneut mit --2fa-code CODE."
    )


def poll_once(api: Any, name_filter: set[str] | None = None) -> list[DeviceSnapshot]:
    timestamp = utc_now_iso()
    snapshots: list[DeviceSnapshot] = []

    for device in api.devices:
        raw = device.data if hasattr(device, "data") else device
        name = str(raw.get("name") or "")
        if name_filter and name not in name_filter:
            continue
        snapshots.append(to_snapshot(raw, timestamp))

    return snapshots


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Liest Find-My-Standorte regelmaessig aus und speichert sie in CSV."
    )
    parser.add_argument("--apple-id", default=os.getenv("APPLE_ID"), required=False)
    parser.add_argument("--password", default=os.getenv("APPLE_PASSWORD"), required=False)
    parser.add_argument("--interval-minutes", type=int, default=5)
    parser.add_argument("--output", default="findmy_locations.csv")
    parser.add_argument(
        "--device-name",
        action="append",
        default=[],
        help="Optional mehrfach setzen, z.B. --device-name CarPhone1",
    )
    parser.add_argument("--trusted-device-index", type=int, default=None)
    parser.add_argument("--2fa-code", dest="two_factor_code", default=None)
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="Optional: nach N Durchlaeufen beenden, z.B. fuer Tests oder cron.",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    if not args.apple_id or not args.password:
        print(
            "Fehlende Zugangsdaten. Nutze --apple-id/--password oder APPLE_ID/APPLE_PASSWORD.",
            file=sys.stderr,
        )
        return 2

    if args.interval_minutes < 1:
        print("--interval-minutes muss >= 1 sein.", file=sys.stderr)
        return 2

    if args.iterations is not None and args.iterations < 1:
        print("--iterations muss >= 1 sein.", file=sys.stderr)
        return 2

    try:
        api = authenticate(
            args.apple_id,
            args.password,
            trusted_device_index=args.trusted_device_index,
            two_factor_code=args.two_factor_code,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    output_path = Path(args.output).expanduser().resolve()
    name_filter = set(args.device_name) if args.device_name else None

    iteration = 0
    while True:
        iteration += 1
        snapshots = poll_once(api, name_filter=name_filter)
        append_csv(output_path, snapshots)
        print(f"[{utc_now_iso()}] {len(snapshots)} Geraete protokolliert -> {output_path}")

        if args.iterations is not None and iteration >= args.iterations:
            return 0

        time.sleep(args.interval_minutes * 60)


def main() -> int:
    return run(build_parser().parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
