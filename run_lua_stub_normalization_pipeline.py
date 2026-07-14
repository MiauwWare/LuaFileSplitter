from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys


def run_step(step_name: str, command: list[str]) -> int:
    print(f"\n[{step_name}] Running: {' '.join(command)}")
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        print(f"[{step_name}] Failed with exit code {result.returncode}")
        return result.returncode
    print(f"[{step_name}] Completed")
    return 0


def confirm_overwrite_or_abort(message: str) -> None:
    print(message)
    reply = input("Continue? [y/N]: ").strip().lower()
    if reply not in {"y", "yes"}:
        raise SystemExit("Aborted by user.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run all Lua stub normalization passes in sequence (signatures, missing returns, type names, identifiers, circular inheritance, duplicate class names)."
    )
    parser.add_argument("in_path", help="Input .lua file or directory")
    parser.add_argument("out_path", nargs="?", help="Optional output .lua file or directory")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")
    args = parser.parse_args()

    script_dir = pathlib.Path(__file__).parent.resolve()
    in_path = pathlib.Path(args.in_path).expanduser().resolve()
    out_path = pathlib.Path(args.out_path).expanduser().resolve() if args.out_path else in_path

    if not in_path.exists():
        raise SystemExit(f"Input path not found: {in_path}")

    if args.out_path is None and not args.dry_run:
        confirm_overwrite_or_abort(
            "WARNING: No output path provided. This pipeline will modify matching files in place."
        )

    steps = [
        (
            "Signatures",
            script_dir / "normalize_lua_stub_signatures.py",
        ),
        (
            "MissingReturns",
            script_dir / "normalize_lua_stub_missing_returns.py",
        ),
        (
            "TypeNames",
            script_dir / "normalize_lua_stub_type_names.py",
        ),
        (
            "Identifiers",
            script_dir / "normalize_lua_stub_identifiers.py",
        ),
        (
            "CircularInheritance",
            script_dir / "normalize_lua_stub_circular_inheritance.py",
        ),
        (
            "DuplicateClasses",
            script_dir / "normalize_lua_stub_duplicate_class_names.py",
        ),
    ]

    for step_name, script_path in steps:
        command = [sys.executable, str(script_path), str(in_path), str(out_path)]
        if args.dry_run:
            command.append("--dry-run")

        code = run_step(step_name, command)
        if code != 0:
            return code

    print("\nPipeline summary: all normalization passes completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
