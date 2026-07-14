from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

TRAILING_COMMA_SIGNATURE_RE = re.compile(r"function\(([^)]*?),\s*\)\s*end")


def normalize_signature(match: re.Match[str]) -> str:
    prefix = match.group(1).rstrip()
    if not prefix:
        return match.group(0)
    return f"function({prefix}, ...) end"


def normalize_text(text: str) -> tuple[str, int]:
    updated, replacements = TRAILING_COMMA_SIGNATURE_RE.subn(normalize_signature, text)
    return updated, replacements


def normalize_file(source_path, target_path, dry_run: bool) -> tuple[bool, int]:
    original = source_path.read_text(encoding="utf-8", errors="replace")
    updated, replacements = normalize_text(original)
    if replacements == 0 or updated == original:
        return False, 0

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(updated, encoding="utf-8", newline="\n")

    return True, replacements


def run(args: argparse.Namespace) -> int:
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
        changed, replacements = normalize_file(job.source, job.target, args.dry_run)
        if not changed:
            continue

        if args.dry_run:
            print(f"[DRY-RUN] {job.source} -> {job.target} : {replacements} replacement(s)")
        else:
            print(f"Updated {job.source} -> {job.target} : {replacements} replacement(s)")

        changed_files += 1
        total_replacements += replacements

    print("\nSummary")
    print(f"  Scanned files: {len(jobs)}")
    print(f"  Files with malformed signatures: {changed_files}")
    print(f"  Total replacements: {total_replacements}")
    if args.dry_run:
        print("  Dry-run mode: no files were written")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize malformed Lua stub signatures like function(self, ) end to function(self, ...) end."
    )
    parser.add_argument("in_path", help="Input .lua file or directory")
    parser.add_argument("out_path", nargs="?", help="Optional output .lua file or directory")
    parser.add_argument("--dry-run", action="store_true", help="Preview replacements without writing files")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
