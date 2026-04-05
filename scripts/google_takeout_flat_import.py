#!/usr/bin/env python3

import argparse
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path


SUPPORTED_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".heic",
    ".heif",
    ".webp",
    ".mp4",
    ".mov",
    ".avi",
    ".m4v",
    ".3gp",
    ".mts",
    ".mkv",
}

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".heic",
    ".heif",
    ".webp",
}

GOOGLE_MEDIA_MARKERS = ("Google Photos", "Google Fotos", "Google\u00a0Fotos")


def iter_media_files(root: Path, *, images_only: bool = False):
    allowed_exts = IMAGE_EXTS if images_only else SUPPORTED_EXTS
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if not any(marker in path.as_posix() for marker in GOOGLE_MEDIA_MARKERS):
            continue
        if path.suffix.lower() not in allowed_exts:
            continue
        yield path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_root", type=Path)
    parser.add_argument("target_dir", type=Path)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("/tmp/google_takeout_flat_import_manifest.json"),
    )
    parser.add_argument(
        "--clear-target",
        action="store_true",
        help="Delete existing files in the target directory before import.",
    )
    parser.add_argument(
        "--images-only",
        action="store_true",
        help="Import only image formats and skip videos.",
    )
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    target_dir = args.target_dir.resolve()

    if not source_root.exists():
        print(f"Source root not found: {source_root}", file=sys.stderr)
        return 1

    target_dir.mkdir(parents=True, exist_ok=True)

    cleared_files = 0
    if args.clear_target:
        for existing in target_dir.iterdir():
            if existing.is_file() or existing.is_symlink():
                existing.unlink()
                cleared_files += 1

    owner = target_dir.stat()
    stats = Counter()
    rows = []

    for source_path in iter_media_files(source_root, images_only=args.images_only):
        target_path = target_dir / source_path.name
        existed_before = target_path.exists()

        if existed_before:
            target_path.unlink()
            stats["overwritten_files"] += 1

        shutil.copy2(source_path, target_path)
        os.chown(target_path, owner.st_uid, owner.st_gid)
        stats["copied_files"] += 1
        stats[f"ext:{source_path.suffix.lower()}"] += 1

        rows.append(
            {
                "source": str(source_path),
                "target": str(target_path),
                "overwrote_existing": existed_before,
            }
        )

    manifest = {
        "source_root": str(source_root),
        "target_dir": str(target_dir),
        "supported_extensions": sorted(IMAGE_EXTS if args.images_only else SUPPORTED_EXTS),
        "summary": {
            **dict(stats),
            "cleared_target_files": cleared_files,
            "images_only": args.images_only,
        },
        "rows": rows,
    }
    args.manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    print(json.dumps(manifest["summary"], indent=2, ensure_ascii=False, sort_keys=True))
    print(f"manifest={args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
