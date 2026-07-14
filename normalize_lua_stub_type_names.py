from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

ANNOTATION_LINE_RE = re.compile(r"^\s*---@")
ENUM_LINE_RE = re.compile(r"^\s*---@enum\s+([A-Za-z_][A-Za-z0-9_]*)\b")
CPP_SCOPE_TOKEN_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)+)\b")
ENUM_TYPE_SUFFIX_RE = re.compile(r"\b(E[A-Za-z0-9_]*)_Type\b")


def normalize_token(token: str, enum_names: set[str]) -> str:
    if token.endswith("::Type"):
        base = token[:-6]
        if base in enum_names:
            return base
    return token.replace("::", "_")


def normalize_annotation_line(line: str, enum_names: set[str]) -> tuple[str, int]:
    if not ANNOTATION_LINE_RE.match(line):
        return line, 0

    replacements = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal replacements
        original = match.group(1)
        updated = normalize_token(original, enum_names)
        if updated != original:
            replacements += 1
        return updated

    updated = CPP_SCOPE_TOKEN_RE.sub(repl, line)

    def enum_suffix_repl(match: re.Match[str]) -> str:
        nonlocal replacements
        base = match.group(1)
        if base in enum_names:
            replacements += 1
            return base
        return match.group(0)

    updated = ENUM_TYPE_SUFFIX_RE.sub(enum_suffix_repl, updated)
    return updated, replacements


def collect_enum_names(source_paths: list[pathlib.Path]) -> set[str]:
    enum_names: set[str] = set()
    for source_path in source_paths:
        text = source_path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            match = ENUM_LINE_RE.match(line)
            if match:
                enum_names.add(match.group(1))
    return enum_names


def process_file(source_path, target_path, dry_run: bool, enum_names: set[str]) -> tuple[bool, int]:
    original = source_path.read_text(encoding="utf-8", errors="replace")
    total_replacements = 0
    out_lines: list[str] = []

    for line in original.splitlines(keepends=True):
        updated_line, replacements = normalize_annotation_line(line, enum_names)
        total_replacements += replacements
        out_lines.append(updated_line)

    if total_replacements == 0:
        return False, 0

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text("".join(out_lines), encoding="utf-8", newline="\n")

    return True, total_replacements


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Normalize C++ scope type names (A::B) to Lua-safe names (A_B) in EmmyLua annotation lines."
    )
    parser.add_argument("in_path", help="Input .lua file or directory")
    parser.add_argument("out_path", nargs="?", help="Optional output .lua file or directory")
    parser.add_argument("--dry-run", action="store_true", help="Preview replacements without writing files")
    args = parser.parse_args()

    in_path = pathlib.Path(args.in_path)
    out_path = pathlib.Path(args.out_path) if args.out_path is not None else None
    jobs, in_place = resolve_lua_jobs_optional_out(in_path, out_path)
    enum_names = collect_enum_names([job.source for job in jobs])

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will modify matching files in place."
        )

    changed = 0
    replacements = 0

    for job in jobs:
        did_change, repl_count = process_file(job.source, job.target, args.dry_run, enum_names)
        if not did_change:
            continue
        changed += 1
        replacements += repl_count
        if args.dry_run:
            print(f"[DRY-RUN] {job.source} -> {job.target} : {repl_count} replacement(s)")
        else:
            print(f"Updated {job.source} -> {job.target} : {repl_count} replacement(s)")

    print("\nSummary")
    print(f"  Scanned files: {len(jobs)}")
    print(f"  Changed files: {changed}")
    print(f"  Total replacements: {replacements}")
    if args.dry_run:
        print("  Dry-run mode: no files were written")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
