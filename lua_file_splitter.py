from __future__ import annotations

import argparse
import pathlib
import re
import shutil
from dataclasses import dataclass
from typing import Iterable

from stub_cli_common import confirm_in_place_or_abort

CLASS_RE = re.compile(r"^\s*---@class\s+")
LOCAL_RE = re.compile(r"^\s*local\s+[A-Za-z_][A-Za-z0-9_]*\s*=")
PART_FILE_RE = re.compile(r"\.part\d+\.lua$", re.IGNORECASE)


@dataclass(slots=True)
class Block:
    lines: list[str]
    locals_count: int = 0


def count_locals(lines: Iterable[str]) -> int:
    return sum(1 for line in lines if LOCAL_RE.match(line))


def parse_blocks(lines: list[str]) -> tuple[list[str], list[Block]]:
    header: list[str] = []
    blocks: list[Block] = []
    current: Block | None = None
    seen_first_class = False

    for line in lines:
        if CLASS_RE.match(line):
            seen_first_class = True
            if current is not None:
                blocks.append(current)
            current = Block(lines=[])

        if not seen_first_class:
            header.append(line)
            continue

        if current is None:
            continue

        current.lines.append(line)
        if LOCAL_RE.match(line):
            current.locals_count += 1

    if current is not None:
        blocks.append(current)

    return header, blocks


def build_split_parts(lines: list[str], max_locals: int) -> list[list[str]]:
    if max_locals <= 0:
        raise ValueError("max_locals must be greater than 0")

    header, blocks = parse_blocks(lines)
    if not blocks:
        return []

    parts: list[list[str]] = []
    current_lines: list[str] = list(header)
    current_locals = 0

    for block in blocks:
        would_exceed = (current_locals + block.locals_count) > max_locals
        if would_exceed and current_locals > 0:
            parts.append(current_lines)
            current_lines = []
            current_locals = 0

        current_lines.extend(block.lines)
        current_locals += block.locals_count

    if current_lines:
        parts.append(current_lines)

    return parts


def split_file_text(text: str, max_locals: int) -> list[str]:
    if not text:
        return []
    lines = text.splitlines(keepends=True)
    parts = build_split_parts(lines, max_locals)
    return ["".join(part) for part in parts]


def split_file(source_file: pathlib.Path, out_dir: pathlib.Path, max_locals: int) -> list[pathlib.Path]:
    text = source_file.read_text(encoding="utf-8", errors="replace")
    if not text:
        return []

    parts = split_file_text(text, max_locals)
    if not parts:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[pathlib.Path] = []
    base_name = source_file.stem

    for idx, part_text in enumerate(parts, start=1):
        out_path = out_dir / f"{base_name}.part{idx:02d}.lua"
        out_path.write_text(part_text, encoding="utf-8", newline="\n")
        created.append(out_path)

    return created


def should_skip_part_file(path: pathlib.Path, include_part_files: bool) -> bool:
    if include_part_files:
        return False
    return PART_FILE_RE.search(path.name) is not None


def resolve_output_root(in_path: pathlib.Path, out_path: pathlib.Path | None) -> tuple[pathlib.Path, bool]:
    in_path = in_path.expanduser().resolve()

    if out_path is None:
        return in_path, True

    out_path = out_path.expanduser().resolve()
    if in_path.is_file():
        if out_path.exists() and out_path.is_file():
            raise ValueError("Output must be a directory when input is a file")
        return out_path, False

    if in_path.is_dir():
        if out_path.exists() and out_path.is_file():
            raise ValueError("Output must be a directory when input is a directory")
        return out_path, False

    raise FileNotFoundError(f"Input path not found: {in_path}")


def run_single(source: pathlib.Path, out_root: pathlib.Path, max_locals: int, dry_run: bool, in_place: bool) -> int:
    if not source.exists() or not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")

    out_dir = out_root if out_root.is_dir() or not out_root.suffix else out_root.parent

    text = source.read_text(encoding="utf-8", errors="replace")
    local_count = count_locals(text.splitlines(keepends=True))

    if dry_run:
        print(f"[DRY-RUN] Would split: {source} (locals={local_count}) -> {out_dir}")
        return 0

    parts = split_file(source, out_dir, max_locals)
    if in_place and parts:
        source.unlink()

    print(f"Split: {source} (locals={local_count}) -> {len(parts)} part(s)")
    return 0


def run_directory(root: pathlib.Path, out_root: pathlib.Path, max_locals: int, dry_run: bool, include_part_files: bool, in_place: bool) -> int:
    if not root.exists() or not root.is_dir():
        raise NotADirectoryError(f"Input directory not found: {root}")

    scanned = 0
    split_candidates = 0
    written_files = 0
    copied_files = 0

    for src in root.rglob("*.lua"):
        if should_skip_part_file(src, include_part_files):
            continue

        scanned += 1
        text = src.read_text(encoding="utf-8", errors="replace")
        if not text:
            continue

        line_list = text.splitlines(keepends=True)
        local_count = count_locals(line_list)

        if in_place:
            dst_file = src
            dst_dir = src.parent
        else:
            rel_path = src.relative_to(root)
            dst_file = out_root / rel_path
            rel_parent = src.parent.relative_to(root)
            dst_dir = out_root / rel_parent

        if local_count <= max_locals:
            if in_place:
                continue

            if dry_run:
                print(f"[DRY-RUN] Would copy: {src} -> {dst_file}")
                continue

            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst_file)
            copied_files += 1
            continue

        split_candidates += 1

        if dry_run:
            print(f"[DRY-RUN] Would split: {src} (locals={local_count}) -> {dst_dir}")
            continue

        if not in_place and dst_file.exists():
            dst_file.unlink()

        parts = split_file(src, dst_dir, max_locals)
        written_files += len(parts)

        if in_place and parts:
            src.unlink()

        print(f"Split: {src} (locals={local_count}) -> {len(parts)} part(s)")

    print("\nSummary")
    print(f"  Scanned Lua files: {scanned}")
    print(f"  Files needing split: {split_candidates}")
    print(f"  Non-split files copied: {copied_files}")
    print(f"  Output part files written: {written_files}")
    if dry_run:
        print("  Dry-run mode: no files were written")

    return 0


def run(args: argparse.Namespace) -> int:
    in_path = pathlib.Path(args.in_path).expanduser().resolve()
    out_root, in_place = resolve_output_root(in_path, args.out_path)

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will modify files in place and may delete original unsplit files when split parts are created."
        )

    if in_path.is_file():
        return run_single(in_path, out_root, args.max_locals, args.dry_run, in_place)

    return run_directory(in_path, out_root, args.max_locals, args.dry_run, args.include_part_files, in_place)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Split large Lua type stubs/files by local-variable declaration thresholds with auto file/directory input."
    )
    parser.add_argument("in_path", help="Input Lua file or directory")
    parser.add_argument("out_path", nargs="?", type=pathlib.Path, help="Optional output directory")
    parser.add_argument(
        "--max-locals",
        type=int,
        default=180,
        help="Maximum local declarations per output file (default: 180)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be written without writing files")
    parser.add_argument(
        "--include-part-files",
        action="store_true",
        help="Also process files already named *.partNN.lua",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
