from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

CLASS_WITH_PARENT_RE = re.compile(r"^(\s*---@class\s+)([A-Za-z_][A-Za-z0-9_]*)(\s*:\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*)$")


def normalize_line(line: str) -> tuple[str, int]:
    match = CLASS_WITH_PARENT_RE.match(line)
    if not match:
        return line, 0

    prefix, class_name, _, parent_name, trailing = match.groups()
    if class_name != parent_name:
        return line, 0

    newline = "\n" if line.endswith("\n") else ""
    updated = f"{prefix}{class_name}{trailing}{newline}"
    return updated, 1


def process_file(source: pathlib.Path, target: pathlib.Path, dry_run: bool) -> tuple[bool, int]:
    original = source.read_text(encoding="utf-8", errors="replace")
    replacements = 0
    lines: list[str] = []

    for line in original.splitlines(keepends=True):
        updated, changed = normalize_line(line)
        lines.append(updated)
        replacements += changed

    updated_text = "".join(lines)
    if replacements == 0 or updated_text == original:
        return False, 0

    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(updated_text, encoding="utf-8", newline="\n")

    return True, replacements


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Normalize circular self-inheritance in Lua @class annotations (A : A -> A)."
    )
    parser.add_argument("in_path", help="Input .lua file or directory")
    parser.add_argument("out_path", nargs="?", help="Optional output .lua file or directory")
    parser.add_argument("--dry-run", action="store_true", help="Preview replacements without writing files")
    args = parser.parse_args()

    in_path = pathlib.Path(args.in_path)
    out_path = pathlib.Path(args.out_path) if args.out_path is not None else None
    jobs, in_place = resolve_lua_jobs_optional_out(in_path, out_path)

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will modify matching files in place."
        )

    changed_files = 0
    total_replacements = 0

    for job in jobs:
        changed, replacements = process_file(job.source, job.target, args.dry_run)
        if not changed:
            continue

        changed_files += 1
        total_replacements += replacements

        if args.dry_run:
            print(f"[DRY-RUN] {job.source} -> {job.target} : {replacements} replacement(s)")
        else:
            print(f"Updated {job.source} -> {job.target} : {replacements} replacement(s)")

    print("\nSummary")
    print(f"  Scanned files: {len(jobs)}")
    print(f"  Changed files: {changed_files}")
    print(f"  Total replacements: {total_replacements}")
    if args.dry_run:
        print("  Dry-run mode: no files were written")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
