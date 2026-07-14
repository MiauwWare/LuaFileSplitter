from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

ANNOTATION_RE = re.compile(r"^\s*---@")
RETURN_ANNOTATION_RE = re.compile(r"^\s*---@return\b")
TRAILING_END_RE = re.compile(r"\s*end\s*$")


def should_reset_pending(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    return not ANNOTATION_RE.match(line)


def needs_injected_return(line: str, pending_return: bool) -> bool:
    if not pending_return:
        return False
    stripped = line.strip()
    is_function_stub = (
        stripped.startswith("function ") or "= function(" in stripped
    ) and stripped.endswith("end")
    if not is_function_stub:
        return False
    if " return " in line or line.strip().endswith(" return"):
        return False
    return True


def inject_return_nil(line: str) -> str:
    newline = "\n" if line.endswith("\n") else ""
    core = line[:-1] if newline else line
    updated = TRAILING_END_RE.sub(" return nil end", core)
    return updated + newline


def process_file(source: pathlib.Path, target: pathlib.Path, dry_run: bool) -> tuple[bool, int]:
    original = source.read_text(encoding="utf-8", errors="replace")
    out_lines: list[str] = []
    replacements = 0
    pending_return = False

    for line in original.splitlines(keepends=True):
        if RETURN_ANNOTATION_RE.match(line):
            pending_return = True
            out_lines.append(line)
            continue

        if ANNOTATION_RE.match(line):
            out_lines.append(line)
            continue

        if needs_injected_return(line, pending_return):
            out_lines.append(inject_return_nil(line))
            replacements += 1
            pending_return = False
            continue

        out_lines.append(line)
        if should_reset_pending(line):
            pending_return = False

    updated = "".join(out_lines)
    if replacements == 0 or updated == original:
        return False, 0

    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(updated, encoding="utf-8", newline="\n")

    return True, replacements


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Normalize one-line Lua stubs by adding explicit return values when @return annotations are present."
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
