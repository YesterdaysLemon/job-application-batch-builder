#!/usr/bin/env python3
"""Create a deterministic ZIP containing only final application artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import zipfile


FIXED_TIMESTAMP = (2020, 1, 1, 0, 0, 0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Package role-folder DOCX/PDF artifacts and APPLICATION_GUIDE.md "
            "while excluding QA and temporary files."
        )
    )
    parser.add_argument("batch_directory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--guide-name", default="APPLICATION_GUIDE.md")
    parser.add_argument("--allow-missing-guide", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def collect_files(root: Path, guide_name: str) -> list[Path]:
    files: list[Path] = []
    guide = root / guide_name
    if guide.is_file():
        files.append(guide)

    for role in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        if role.is_symlink() or not role.is_dir() or role.name.startswith(("_", ".")):
            continue
        for path in sorted(role.iterdir(), key=lambda item: item.name.casefold()):
            if (
                not path.is_symlink()
                and path.is_file()
                and path.suffix.lower() in {".docx", ".pdf"}
            ):
                files.append(path)
    return files


def main() -> int:
    args = parse_args()
    root = args.batch_directory.resolve()
    if not root.exists() or not root.is_dir():
        print(f"error: batch directory does not exist: {root}", file=sys.stderr)
        return 2
    guide = root / args.guide_name
    if not guide.is_file() and not args.allow_missing_guide:
        print(
            f"error: required application guide is missing: {args.guide_name}",
            file=sys.stderr,
        )
        return 1
    for child in root.iterdir():
        if child.is_symlink():
            print(
                f"error: symlinks are not permitted in the batch root: {child.name}",
                file=sys.stderr,
            )
            return 1
        if child.is_dir() and not child.name.startswith(("_", ".")):
            for path in child.iterdir():
                if path.is_symlink():
                    print(
                        f"error: symlinks are not permitted in role folders: "
                        f"{child.name}/{path.name}",
                        file=sys.stderr,
                    )
                    return 1

    output = (
        args.output.resolve()
        if args.output
        else root.with_name(f"{root.name}.zip")
    )
    if output.exists() and not args.force:
        print(
            f"error: output already exists: {output}; pass --force to replace it",
            file=sys.stderr,
        )
        return 2

    files = collect_files(root, args.guide_name)
    if not files:
        print("error: no final application artifacts found", file=sys.stderr)
        return 1

    output.parent.mkdir(parents=True, exist_ok=True)
    mode = "w"
    with zipfile.ZipFile(
        output,
        mode=mode,
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for path in files:
            relative = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(relative, date_time=FIXED_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)

    print(f"created {output}")
    print(f"files={len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
