#!/usr/bin/env python3

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple


SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
EXIFTOOL_BATCH_SIZE = 200
EXIFTOOL_WRITE_TIMEOUT_SECONDS = 1


@dataclass
class MergeItem:
    media_path: Path
    json_path: Path
    photo_ts: Optional[int]
    lat: float
    lon: float


def load_google_json(json_path: Path) -> Optional[MergeItem]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    title = data.get("title")
    if not title or not isinstance(title, str):
        return None
    if "/" in title or "\\" in title:
        return None

    media_path = json_path.with_name(title)
    if not media_path.exists():
        return None
    if media_path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
        return None

    ts_raw = ((data.get("photoTakenTime") or {}).get("timestamp"))
    try:
        photo_ts = int(ts_raw) if ts_raw else None
    except (TypeError, ValueError):
        photo_ts = None

    geo = data.get("geoDataExif") or data.get("geoData") or {}
    lat = float(geo.get("latitude") or 0.0)
    lon = float(geo.get("longitude") or 0.0)
    return MergeItem(
        media_path=media_path,
        json_path=json_path,
        photo_ts=photo_ts,
        lat=lat,
        lon=lon,
    )


def exiftool_json(paths: List[Path]) -> Dict[str, dict]:
    output = {}
    exiftool_path = shutil.which("exiftool")
    for idx in range(0, len(paths), EXIFTOOL_BATCH_SIZE):
        chunk = paths[idx : idx + EXIFTOOL_BATCH_SIZE]
        if not chunk:
            continue
        if exiftool_path:
            cmd = [
                exiftool_path,
                "-j",
                "-DateTimeOriginal",
                "-CreateDate",
                "-GPSLatitude",
                "-GPSLongitude",
                *[str(p) for p in chunk],
            ]
        else:
            cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                "/:/host",
                "ubuntu:24.04",
                "bash",
                "-lc",
                (
                    "set -e; "
                    "apt-get update >/dev/null; "
                    "apt-get install -y libimage-exiftool-perl >/dev/null; "
                    "exiftool -j -DateTimeOriginal -CreateDate -GPSLatitude -GPSLongitude "
                    + " ".join(shlex.quote(f"/host{str(p)}") for p in chunk)
                ),
            ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        rows = json.loads(result.stdout)
        for row in rows:
            source = row.pop("SourceFile", "")
            if not exiftool_path:
                source = source.removeprefix("/host")
            output[source] = row
    return output


def exiftool_apply(commands: List[Tuple[str, List[str]]]) -> Dict[str, str]:
    failures: Dict[str, str] = {}
    exiftool_path = shutil.which("exiftool")
    for idx in range(0, len(commands), EXIFTOOL_BATCH_SIZE):
        chunk = commands[idx : idx + EXIFTOOL_BATCH_SIZE]
        if not chunk:
            continue
        if exiftool_path:
            for media_path, args in chunk:
                actual_args = [
                    arg.removeprefix("/host") if arg.startswith("/host/") else arg
                    for arg in args
                ]
                try:
                    result = subprocess.run(
                        [exiftool_path, "-overwrite_original", *actual_args],
                        capture_output=True,
                        text=True,
                        timeout=EXIFTOOL_WRITE_TIMEOUT_SECONDS,
                    )
                    if result.returncode != 0:
                        failures[media_path] = (result.stderr or result.stdout).strip()
                except subprocess.TimeoutExpired:
                    failures[media_path] = (
                        f"Timed out after {EXIFTOOL_WRITE_TIMEOUT_SECONDS}s while writing EXIF"
                    )
        else:
            script_lines = [
                "set -e",
                "apt-get update >/dev/null",
                "apt-get install -y libimage-exiftool-perl >/dev/null",
            ]
            for _, args in chunk:
                script_lines.append(
                    "if ! exiftool -overwrite_original "
                    + " ".join(shlex.quote(arg) for arg in args)
                    + " >/dev/null 2>/tmp/exiftool.err; then "
                    + "cat /tmp/exiftool.err >&2; "
                    + "fi"
                )
            cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                "/:/host",
                "ubuntu:24.04",
                "bash",
                "-lc",
                "; ".join(script_lines),
            ]
            subprocess.run(cmd, check=True)
    return failures


def format_exif_datetime(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y:%m:%d %H:%M:%S")


def parse_exif_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None

    normalized = value.strip()
    formats = [
        "%Y:%m:%d %H:%M:%S%z",
        "%Y:%m:%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S",
    ]
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized, fmt)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        except ValueError:
            continue
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("/tmp/google_takeout_safe_merge_report.json"),
    )
    args = parser.parse_args()

    root = args.root.resolve()
    if not root.exists():
        print(f"Root not found: {root}", file=sys.stderr)
        return 1

    items: List[MergeItem] = []
    unmatched_json = 0
    for json_path in sorted(root.rglob("*.json")):
        item = load_google_json(json_path)
        if item is None:
            unmatched_json += 1
            continue
        items.append(item)

    metadata = exiftool_json([item.media_path for item in items])

    counters = Counter()
    commands: List[Tuple[str, List[str]]] = []
    report_rows = []

    for item in items:
        current = metadata.get(str(item.media_path), {})
        existing_date_raw = current.get("DateTimeOriginal") or current.get("CreateDate")
        existing_date = parse_exif_datetime(existing_date_raw)
        json_date = (
            datetime.fromtimestamp(item.photo_ts, tz=timezone.utc).replace(tzinfo=None)
            if item.photo_ts
            else None
        )
        has_date = existing_date is not None
        has_gps = bool(current.get("GPSLatitude") and current.get("GPSLongitude"))

        args_for_file: List[str] = []
        actions: List[str] = []

        if not has_date and item.photo_ts:
            dt = format_exif_datetime(item.photo_ts)
            args_for_file.extend([f"-DateTimeOriginal={dt}", f"-CreateDate={dt}"])
            actions.append("set_missing_date_from_json")
            counters["set_missing_date_from_json"] += 1
        elif existing_date and json_date and json_date < existing_date:
            dt = format_exif_datetime(item.photo_ts)
            args_for_file.extend([f"-DateTimeOriginal={dt}", f"-CreateDate={dt}"])
            actions.append("replaced_date_with_older_json")
            counters["replaced_date_with_older_json"] += 1
        else:
            counters["kept_existing_date"] += 1

        if not has_gps and (item.lat or item.lon):
            args_for_file.extend(
                [f"-GPSLatitude={item.lat}", f"-GPSLongitude={item.lon}"]
            )
            actions.append("set_gps")
            counters["set_gps"] += 1
        elif item.lat or item.lon:
            counters["kept_existing_gps"] += 1

        if args_for_file:
            args_for_file.append(f"/host{str(item.media_path)}")
            commands.append((str(item.media_path), args_for_file))
            counters["changed_files"] += 1
        else:
            counters["unchanged_files"] += 1

        report_rows.append(
            {
                "media": str(item.media_path),
                "json": str(item.json_path),
                "actions": actions,
                "existing_date": existing_date_raw,
                "existing_date_parsed": existing_date.isoformat() if existing_date else None,
                "existing_gps": {
                    "lat": current.get("GPSLatitude"),
                    "lon": current.get("GPSLongitude"),
                },
                "json_photo_ts": item.photo_ts,
                "json_date_parsed": json_date.isoformat() if json_date else None,
                "json_lat": item.lat,
                "json_lon": item.lon,
                "write_error": None,
            }
        )

    failures = exiftool_apply(commands)
    counters["write_errors"] = len(failures)
    for row in report_rows:
        row["write_error"] = failures.get(row["media"])

    report = {
        "root": str(root),
        "supported_extensions": sorted(SUPPORTED_IMAGE_EXTS),
        "matched_items": len(items),
        "unmatched_json": unmatched_json,
        "summary": dict(counters),
        "rows": report_rows,
    }
    args.report.write_text(json.dumps(report, indent=2))

    print(json.dumps(report["summary"], indent=2, sort_keys=True))
    print(f"report={args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
