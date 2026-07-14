from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

CLASS_LINE_RE = re.compile(r"^(\s*---@class\s+)([^:]+?)(\s*:\s*.+)?\s*$")
VALID_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def sanitize_identifier(name: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9_]", "_", name.strip())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")

    if not sanitized:
        return "GeneratedIdentifier"
    if not re.match(r"^[A-Za-z_]", sanitized):
        sanitized = f"_{sanitized}"
    return sanitized


def collect_invalid_class_names(text: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        match = CLASS_LINE_RE.match(line)
        if not match:
            continue

        raw_name = match.group(2).strip()
        if VALID_IDENT_RE.match(raw_name):
            continue

        fixed = sanitize_identifier(raw_name)
        if raw_name != fixed:
            mapping[raw_name] = fixed

    return mapping


def rewrite_line(line: str, class_map: dict[str, str]) -> tuple[str, int]:
    updated = line
    replacements = 0

    class_match = CLASS_LINE_RE.match(updated)
    if class_match:
        raw_name = class_match.group(2).strip()
        if raw_name in class_map:
            prefix, _, suffix = class_match.groups()
            tail = suffix or ""
            updated = f"{prefix}{class_map[raw_name]}{tail}\n" if line.endswith("\n") else f"{prefix}{class_map[raw_name]}{tail}"
            replacements += 1
            return updated, replacements

    for old_name, new_name in class_map.items():
        # Replace explicit class references in annotations.
        if updated.lstrip().startswith("---@"):
            count = updated.count(old_name)
            if count > 0:
                updated = updated.replace(old_name, new_name)
                replacements += count
            continue

        pattern_local = rf"\blocal\s+{re.escape(old_name)}(?=\s*=)"
        updated, count = re.subn(pattern_local, f"local {new_name}", updated)
        replacements += count

        pattern_function = rf"\bfunction\s+{re.escape(old_name)}(?=[:.])"
        updated, count = re.subn(pattern_function, f"function {new_name}", updated)
        replacements += count

        pattern_indexed = rf"{re.escape(old_name)}(?=\s*\[)"
        updated, count = re.subn(pattern_indexed, new_name, updated)
        replacements += count

        pattern_method = rf"{re.escape(old_name)}(?=[:.])"
        updated, count = re.subn(pattern_method, new_name, updated)
        replacements += count

    return updated, replacements


def process_file(source_path: pathlib.Path, target_path: pathlib.Path, dry_run: bool) -> tuple[bool, int, int]:
    original = source_path.read_text(encoding="utf-8", errors="replace")
    class_map = collect_invalid_class_names(original)
    if not class_map:
        return False, 0, 0

    out_lines: list[str] = []
    replacements = 0
    for line in original.splitlines(keepends=True):
        updated, count = rewrite_line(line, class_map)
        out_lines.append(updated)
        replacements += count

    updated_text = "".join(out_lines)
    if updated_text == original:
        return False, 0, 0

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(updated_text, encoding="utf-8", newline="\n")

    return True, len(class_map), replacements


def run(args: argparse.Namespace) -> int:
    in_path = pathlib.Path(args.in_path)
    out_path = pathlib.Path(args.out_path) if args.out_path is not None else None
    jobs, in_place = resolve_lua_jobs_optional_out(in_path, out_path)

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will modify matching files in place."
        )

    changed = 0
    normalized_classes = 0
    replacements = 0

    for job in jobs:
        did_change, class_count, repl_count = process_file(job.source, job.target, args.dry_run)
        if not did_change:
            continue

        changed += 1
        normalized_classes += class_count
        replacements += repl_count

        if args.dry_run:
            print(
                f"[DRY-RUN] {job.source} -> {job.target} : "
                f"normalized {class_count} class(es), {repl_count} replacement(s)"
            )
        else:
            print(
                f"Updated {job.source} -> {job.target} : "
                f"normalized {class_count} class(es), {repl_count} replacement(s)"
            )

    print("\nSummary")
    print(f"  Scanned files: {len(jobs)}")
    print(f"  Changed files: {changed}")
    print(f"  Normalized classes: {normalized_classes}")
    print(f"  Total replacements: {replacements}")
    if args.dry_run:
        print("  Dry-run mode: no files were written")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize invalid Lua class identifiers in generated stubs (spaces, parentheses, symbols)."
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
