from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(slots=True)
class FileJob:
    source: Path
    target: Path


def collect_lua_input_files(in_path: Path) -> list[Path]:
    in_path = in_path.expanduser().resolve()

    if in_path.is_file():
        if in_path.suffix.lower() != ".lua":
            raise ValueError(f"Input file must be a .lua file: {in_path}")
        return [in_path]

    if in_path.is_dir():
        return sorted(in_path.rglob("*.lua"))

    raise FileNotFoundError(f"Input path not found: {in_path}")


def resolve_lua_jobs(in_path: Path, out_path: Path) -> list[FileJob]:
    in_path = in_path.expanduser().resolve()
    out_path = out_path.expanduser().resolve()

    if in_path.is_file():
        if out_path.exists() and out_path.is_dir():
            target = out_path / in_path.name
        else:
            target = out_path
        return [FileJob(source=in_path, target=target)]

    if in_path.is_dir():
        if out_path.exists() and out_path.is_file():
            raise ValueError("Output must be a directory when input is a directory")

        jobs: list[FileJob] = []
        for src in sorted(in_path.rglob("*.lua")):
            rel = src.relative_to(in_path)
            jobs.append(FileJob(source=src, target=out_path / rel))
        return jobs

    raise FileNotFoundError(f"Input path not found: {in_path}")


def resolve_lua_jobs_optional_out(in_path: Path, out_path: Optional[Path]) -> tuple[list[FileJob], bool]:
    in_path = in_path.expanduser().resolve()

    if out_path is None:
        out_path = in_path
        in_place = True
    else:
        out_path = out_path.expanduser().resolve()
        in_place = False

    return resolve_lua_jobs(in_path, out_path), in_place


def confirm_in_place_or_abort(message: str) -> None:
    print(message)
    reply = input("Continue? [y/N]: ").strip().lower()
    if reply not in {"y", "yes"}:
        raise SystemExit("Aborted by user.")
