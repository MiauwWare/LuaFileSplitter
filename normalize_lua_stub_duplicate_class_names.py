from __future__ import annotations

import argparse
import pathlib
import re

from stub_cli_common import confirm_in_place_or_abort, resolve_lua_jobs_optional_out

CLASS_LINE_RE = re.compile(r"^\s*---@class\s+([A-Za-z_][A-Za-z0-9_]*)\b")
ANNOTATION_LINE_RE = re.compile(r"^\s*---@")


def sanitize_suffix(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def collect_declared_classes(text: str) -> set[str]:
    classes: set[str] = set()
    for line in text.splitlines():
        match = CLASS_LINE_RE.match(line)
        if match:
            classes.add(match.group(1))
    return classes


def build_token_replacements(class_map: dict[str, str]) -> re.Pattern[str] | None:
    if not class_map:
        return None
    keys = sorted(class_map.keys(), key=len, reverse=True)
    alternation = "|".join(re.escape(item) for item in keys)
    return re.compile(rf"(?<![A-Za-z0-9_])({alternation})(?![A-Za-z0-9_])")


def rewrite_text(text: str, class_map: dict[str, str]) -> tuple[str, int]:
    token_re = build_token_replacements(class_map)
    if token_re is None:
        return text, 0

    replacements = 0

    def annotation_repl(match: re.Match[str]) -> str:
        nonlocal replacements
        old = match.group(1)
        new = class_map[old]
        if old != new:
            replacements += 1
        return new

    out_lines: list[str] = []
    for line in text.splitlines(keepends=True):
        if ANNOTATION_LINE_RE.match(line):
            updated = token_re.sub(annotation_repl, line)
            out_lines.append(updated)
            continue

        updated = line
        for old, new in class_map.items():
            updated, count = re.subn(
                rf"\b(local\s+){re.escape(old)}(\s*=)",
                rf"\1{new}\2",
                updated,
            )
            replacements += count

            updated, count = re.subn(
                rf"\b(function\s+){re.escape(old)}([:.])",
                rf"\1{new}\2",
                updated,
            )
            replacements += count

        out_lines.append(updated)

    return "".join(out_lines), replacements


def build_rename_maps(file_text: dict[pathlib.Path, str]) -> tuple[dict[pathlib.Path, dict[str, str]], set[str]]:
    class_to_files: dict[str, set[pathlib.Path]] = {}
    per_file_classes: dict[pathlib.Path, set[str]] = {}

    for path, text in file_text.items():
        declared = collect_declared_classes(text)
        per_file_classes[path] = declared
        for class_name in declared:
            class_to_files.setdefault(class_name, set()).add(path)

    duplicated_classes = {name for name, files in class_to_files.items() if len(files) > 1}

    used_names = set(class_to_files.keys())
    rename_maps: dict[pathlib.Path, dict[str, str]] = {}

    for path, classes in per_file_classes.items():
        file_map: dict[str, str] = {}
        suffix = sanitize_suffix(path.stem)

        for class_name in sorted(classes):
            if class_name not in duplicated_classes:
                continue

            candidate = f"{class_name}__{suffix}"
            index = 2
            while candidate in used_names:
                candidate = f"{class_name}__{suffix}_{index}"
                index += 1

            used_names.add(candidate)
            file_map[class_name] = candidate

        if file_map:
            rename_maps[path] = file_map

    return rename_maps, duplicated_classes


def run(args: argparse.Namespace) -> int:
    in_path = pathlib.Path(args.in_path)
    out_path = pathlib.Path(args.out_path) if args.out_path is not None else None
    jobs, in_place = resolve_lua_jobs_optional_out(in_path, out_path)

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will modify matching files in place."
        )

    file_text: dict[pathlib.Path, str] = {}
    target_by_source: dict[pathlib.Path, pathlib.Path] = {}
    for job in jobs:
        source_text = job.source.read_text(encoding="utf-8", errors="replace")
        file_text[job.source] = source_text
        target_by_source[job.source] = job.target

    rename_maps, duplicated_classes = build_rename_maps(file_text)

    changed_files = 0
    total_replacements = 0

    for source, class_map in rename_maps.items():
        updated, replacements = rewrite_text(file_text[source], class_map)
        if replacements == 0 or updated == file_text[source]:
            continue

        target = target_by_source[source]
        if args.dry_run:
            print(
                f"[DRY-RUN] {source} -> {target} : "
                f"renamed {len(class_map)} class(es), {replacements} replacement(s)"
            )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(updated, encoding="utf-8", newline="\n")
            print(
                f"Updated {source} -> {target} : "
                f"renamed {len(class_map)} class(es), {replacements} replacement(s)"
            )

        changed_files += 1
        total_replacements += replacements

    print("\nSummary")
    print(f"  Scanned files: {len(jobs)}")
    print(f"  Duplicate class names found: {len(duplicated_classes)}")
    print(f"  Files changed: {changed_files}")
    print(f"  Total replacements: {total_replacements}")
    if args.dry_run:
        print("  Dry-run mode: no files were written")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Rename duplicated Lua annotation class names to file-scoped names "
            "to reduce duplicate-doc-field diagnostics."
        )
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
