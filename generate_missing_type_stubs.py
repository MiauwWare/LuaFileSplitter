from __future__ import annotations

import argparse
import pathlib
import re
from dataclasses import dataclass

from stub_cli_common import collect_lua_input_files, confirm_in_place_or_abort

CLASS_RE = re.compile(r"^\s*---@class\s+([^:\s]+)")
ENUM_RE = re.compile(r"^\s*---@enum\s+([^\s]+)")
ALIAS_RE = re.compile(r"^\s*---@alias\s+([^\s]+)")
ANNOTATION_RE = re.compile(r"^\s*---@(field|param|return|type|class)\b")
TYPE_TOKEN_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*\b")
VALID_LUA_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

BUILTIN_TYPES = {
    "any",
    "boolean",
    "function",
    "integer",
    "nil",
    "number",
    "self",
    "string",
    "table",
    "thread",
    "userdata",
    "unknown",
    "void",
}

GENERIC_PLACEHOLDER_NAMES = {"T", "K", "V"}
ALLOWED_LOWERCASE_TYPES = {
    "double",
    "float",
    "int8",
    "int16",
    "int32",
    "int64",
    "uint8",
    "uint16",
    "uint32",
    "uint64",
}
UNREAL_PREFIXES = ("A", "U", "F", "E", "T", "I", "S")
PREVIEW_LIMIT = 200
CPP_SCOPE_RE = re.compile(r"::")


@dataclass(slots=True)
class ScanResult:
    declared: set[str]
    referenced: set[str]


def normalize_class_name(raw: str) -> str:
    return normalize_type_name(raw.split("<", 1)[0].strip())


def normalize_type_name(name: str) -> str:
    # Lua annotation tooling does not understand C++ scope syntax like EThing::Type.
    return CPP_SCOPE_RE.sub("_", name)


def parse_leading_type_expression(text: str) -> str:
    expr_chars: list[str] = []
    angle_depth = 0
    square_depth = 0
    paren_depth = 0
    seen_non_space = False
    prev_non_space = ""

    length = len(text)
    idx = 0
    while idx < length:
        char = text[idx]

        if char == "<":
            angle_depth += 1
        elif char == ">" and angle_depth > 0:
            angle_depth -= 1
        elif char == "[":
            square_depth += 1
        elif char == "]" and square_depth > 0:
            square_depth -= 1
        elif char == "(":
            paren_depth += 1
        elif char == ")" and paren_depth > 0:
            paren_depth -= 1

        if (
            seen_non_space
            and char.isspace()
            and angle_depth == 0
            and square_depth == 0
            and paren_depth == 0
        ):
            next_idx = idx
            while next_idx < length and text[next_idx].isspace():
                next_idx += 1

            if next_idx >= length:
                break

            next_char = text[next_idx]
            if next_char.isalpha() and prev_non_space not in {"|", "&", ",", "<", ">"}:
                break

        expr_chars.append(char)
        if not char.isspace():
            seen_non_space = True
            prev_non_space = char
        idx += 1

    return "".join(expr_chars).strip()


def extract_types_from_line(line: str) -> list[str]:
    stripped = line.strip()
    if not ANNOTATION_RE.match(stripped):
        return []

    type_expressions: list[str] = []

    if stripped.startswith("---@class "):
        body = stripped[len("---@class ") :]
        if ":" in body:
            _, parent = body.split(":", 1)
            type_expressions.append(parent.strip())
        return type_expressions

    if stripped.startswith("---@field "):
        body = stripped[len("---@field ") :].strip()
        parts = body.split(None, 1)
        if len(parts) == 2:
            type_expressions.append(parse_leading_type_expression(parts[1].strip()))
        return type_expressions

    if stripped.startswith("---@param "):
        body = stripped[len("---@param ") :].strip()
        parts = body.split(None, 1)
        if len(parts) == 2:
            type_expressions.append(parse_leading_type_expression(parts[1].strip()))
        return type_expressions

    if stripped.startswith("---@return "):
        body = stripped[len("---@return ") :].strip()
        if body:
            type_expressions.append(parse_leading_type_expression(body))
        return type_expressions

    if stripped.startswith("---@type "):
        body = stripped[len("---@type ") :].strip()
        if body:
            type_expressions.append(parse_leading_type_expression(body))
        return type_expressions

    return []


def extract_type_tokens(type_expression: str) -> set[str]:
    tokens: set[str] = set()
    for token in TYPE_TOKEN_RE.findall(type_expression):
        token = normalize_type_name(token)
        if token in BUILTIN_TYPES:
            continue
        if token in GENERIC_PLACEHOLDER_NAMES:
            continue
        if token[0].islower() and token not in ALLOWED_LOWERCASE_TYPES:
            continue
        if len(token) == 1:
            continue
        if token not in ALLOWED_LOWERCASE_TYPES:
            is_unreal_prefixed = token.startswith(UNREAL_PREFIXES) and len(token) > 1 and token[1].isupper()
            is_underscore_type = "_" in token and token[0].isupper()
            if not (is_unreal_prefixed or is_underscore_type):
                continue
        tokens.add(token)
    return tokens


def scan_lua_files(paths: list[pathlib.Path]) -> ScanResult:
    declared: set[str] = set()
    referenced: set[str] = set()

    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            class_match = CLASS_RE.match(line)
            if class_match:
                declared.add(normalize_class_name(class_match.group(1)))

            enum_match = ENUM_RE.match(line)
            if enum_match:
                declared.add(normalize_class_name(enum_match.group(1)))

            alias_match = ALIAS_RE.match(line)
            if alias_match:
                declared.add(normalize_class_name(alias_match.group(1)))

            for type_expr in extract_types_from_line(line):
                referenced.update(extract_type_tokens(type_expr))

    return ScanResult(declared=declared, referenced=referenced)


def format_stub(type_name: str) -> str:
    if VALID_LUA_IDENT_RE.match(type_name):
        return f"---@class {type_name}\nlocal {type_name} = {{}};\n"
    return f"---@class {type_name}\n"


def build_stub_chunk(stub_names: list[str]) -> str:
    chunk_lines: list[str] = ["---@meta\n", "\n", "-- Auto-generated missing stubs\n"]
    for type_name in stub_names:
        chunk_lines.append("\n")
        chunk_lines.append(format_stub(type_name))
    return "".join(chunk_lines)


def find_existing_part_files(base_output_file: pathlib.Path) -> list[pathlib.Path]:
    pattern = f"{base_output_file.stem}.part*.lua"
    return sorted(base_output_file.parent.glob(pattern))


def write_single_output(out_file: pathlib.Path, missing: list[str], dry_run: bool) -> None:
    if dry_run:
        print(f"Would write {len(missing)} missing type stubs to: {out_file}")
        for name in missing[:PREVIEW_LIMIT]:
            print(f"  {name}")
        return

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(build_stub_chunk(missing), encoding="utf-8", newline="\n")
    print(f"Wrote {len(missing)} missing type stubs to: {out_file}")


def write_part_outputs(base_output_file: pathlib.Path, missing: list[str], max_stubs: int, dry_run: bool) -> None:
    if max_stubs <= 0:
        raise ValueError("max_stubs must be greater than 0")

    part_count = (len(missing) + max_stubs - 1) // max_stubs

    if dry_run:
        print(
            f"Would write {len(missing)} missing type stubs into {part_count} part file(s) "
            f"(max {max_stubs} stubs/file) under: {base_output_file.parent}"
        )
        for name in missing[:PREVIEW_LIMIT]:
            print(f"  {name}")
        return

    base_output_file.parent.mkdir(parents=True, exist_ok=True)
    existing_parts = find_existing_part_files(base_output_file)

    written_paths: list[pathlib.Path] = []
    for idx in range(part_count):
        chunk = missing[idx * max_stubs : (idx + 1) * max_stubs]
        part_path = base_output_file.parent / f"{base_output_file.stem}.part{idx + 1:02d}.lua"
        part_path.write_text(build_stub_chunk(chunk), encoding="utf-8", newline="\n")
        written_paths.append(part_path)

    written_set = {p.resolve() for p in written_paths}
    stale_count = 0
    for old_part in existing_parts:
        if old_part.resolve() in written_set:
            continue
        old_part.unlink()
        stale_count += 1

    print(f"Wrote {part_count} part file(s) under: {base_output_file.parent}")
    if stale_count > 0:
        print(f"Removed {stale_count} stale part file(s)")


def run_generation(input_files: list[pathlib.Path], output_file: pathlib.Path, max_stubs: int, dry_run: bool) -> int:
    scan_files = list(input_files)
    if output_file.exists():
        scan_files.append(output_file)
    scan_files.extend(find_existing_part_files(output_file))
    scan_files = sorted(set(scan_files))

    result = scan_lua_files(scan_files)
    missing = sorted(result.referenced - result.declared)

    print(f"Scanned files: {len(scan_files)}")
    print(f"Declared type names: {len(result.declared)}")
    print(f"Referenced type names: {len(result.referenced)}")
    print(f"Missing type names: {len(missing)}")

    if not missing:
        existing_parts = find_existing_part_files(output_file)
        if max_stubs > 0 and existing_parts:
            if dry_run:
                print(f"Would remove {len(existing_parts)} stale part file(s) under: {output_file.parent}")
            else:
                for part in existing_parts:
                    part.unlink()
                print(f"Removed {len(existing_parts)} stale part file(s) under: {output_file.parent}")
        print("No missing type names found. No updates made.")
        return 0

    if max_stubs > 0:
        write_part_outputs(output_file, missing, max_stubs, dry_run)
    else:
        write_single_output(output_file, missing, dry_run)
    return 0


def resolve_output_file(in_path: pathlib.Path, out_path: pathlib.Path | None) -> tuple[pathlib.Path, bool]:
    in_path = in_path.expanduser().resolve()

    if out_path is None:
        if in_path.is_file():
            return in_path, True
        return in_path / "MissingTypes.lua", True

    out_path = out_path.expanduser().resolve()
    if out_path.exists() and out_path.is_file():
        return out_path, False
    if out_path.suffix.lower() == ".lua":
        return out_path, False
    return out_path / "MissingTypes.lua", False


def run(args: argparse.Namespace) -> int:
    in_path = pathlib.Path(args.in_path).expanduser().resolve()
    output_file, in_place = resolve_output_file(in_path, args.out_path)

    if in_place and not args.dry_run:
        confirm_in_place_or_abort(
            "WARNING: No output path provided. This will write/replace generated stubs in place."
        )

    input_files = collect_lua_input_files(in_path)
    return run_generation(input_files, output_file, args.max_stubs, args.dry_run)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate fallback Lua type stubs with auto-detected file/directory input."
        )
    )

    parser.add_argument("in_path", help="Input .lua file or directory")
    parser.add_argument("out_path", nargs="?", type=pathlib.Path, help="Optional output file or directory")
    parser.add_argument("--max-stubs", type=int, default=0, help="Max stubs per output part file (0 = single file)")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
