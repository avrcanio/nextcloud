#!/usr/bin/env python3

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path


def extract_zip(zip_path: Path, output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(output_dir)


def run_json_command(cmd: list[str]) -> dict:
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f"No stdout for command: {' '.join(cmd)}")
    report_line = lines[-1]
    if "=" not in report_line:
        raise RuntimeError(f"Missing report line in stdout: {result.stdout}")
    _, report_path = report_line.split("=", 1)
    return json.loads(Path(report_path).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("zip_root", type=Path)
    parser.add_argument("target_dir", type=Path)
    parser.add_argument(
        "--staging-root",
        type=Path,
        default=Path("/opt/stacks/nextcloud/uploads/ante-google-takeout/carolina-staging"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("/tmp/google_takeout_carolina_batch_summary.json"),
    )
    parser.add_argument(
        "--detail-dir",
        type=Path,
        default=Path("/tmp/google_takeout_carolina_reports"),
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip ZIPs that already have both merge and import reports.",
    )
    args = parser.parse_args()

    zip_root = args.zip_root.resolve()
    target_dir = args.target_dir.resolve()
    staging_root = args.staging_root.resolve()
    detail_dir = args.detail_dir.resolve()

    if not zip_root.exists():
        print(f"ZIP root not found: {zip_root}", file=sys.stderr)
        return 1

    zips = sorted(zip_root.glob("*.zip"))
    if not zips:
        print(f"No ZIP files found in {zip_root}", file=sys.stderr)
        return 1

    staging_root.mkdir(parents=True, exist_ok=True)
    detail_dir.mkdir(parents=True, exist_ok=True)
    target_dir.mkdir(parents=True, exist_ok=True)

    overall = Counter()
    zip_rows = []

    safe_merge_script = Path("/opt/stacks/nextcloud/scripts/google_takeout_safe_merge.py")
    flat_import_script = Path("/opt/stacks/nextcloud/scripts/google_takeout_flat_import.py")

    for zip_path in zips:
        extracted_dir = staging_root / zip_path.stem
        merge_report_path = detail_dir / f"{zip_path.stem}_merge.json"
        import_manifest_path = detail_dir / f"{zip_path.stem}_import.json"
        if args.resume and merge_report_path.exists() and import_manifest_path.exists():
            merge_report = json.loads(merge_report_path.read_text(encoding="utf-8"))
            import_manifest = json.loads(import_manifest_path.read_text(encoding="utf-8"))
        else:
            extract_zip(zip_path, extracted_dir)

            merge_report = run_json_command(
                [
                    sys.executable,
                    str(safe_merge_script),
                    str(extracted_dir),
                    "--report",
                    str(merge_report_path),
                ]
            )
            import_manifest = run_json_command(
                [
                    sys.executable,
                    str(flat_import_script),
                    str(extracted_dir),
                    str(target_dir),
                    "--images-only",
                    "--manifest",
                    str(import_manifest_path),
                ]
            )

        merge_summary = Counter(merge_report.get("summary") or {})
        import_summary = Counter(import_manifest.get("summary") or {})
        overall["processed_zips"] += 1
        overall["matched_items"] += merge_report.get("matched_items", 0)
        overall["unmatched_json"] += merge_report.get("unmatched_json", 0)
        for key, value in merge_summary.items():
            overall[key] += value
        for key, value in import_summary.items():
            overall[key] += value

        zip_rows.append(
            {
                "zip": str(zip_path),
                "extracted_dir": str(extracted_dir),
                "merge_report": str(merge_report_path),
                "import_manifest": str(import_manifest_path),
                "merge_summary": dict(merge_summary),
                "import_summary": dict(import_summary),
                "matched_items": merge_report.get("matched_items", 0),
                "unmatched_json": merge_report.get("unmatched_json", 0),
            }
        )

    summary = {
        "zip_root": str(zip_root),
        "target_dir": str(target_dir),
        "staging_root": str(staging_root),
        "detail_dir": str(detail_dir),
        "processed_zip_count": len(zips),
        "processed_zips": [str(path) for path in zips],
        "summary": dict(overall),
        "rows": zip_rows,
    }
    args.report.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(summary["summary"], indent=2, ensure_ascii=False, sort_keys=True))
    print(f"report={args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
