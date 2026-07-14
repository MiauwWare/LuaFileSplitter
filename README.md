# Lua File Splitter

`lua_file_splitter.py` helps post-process generated Lua type/stub files so they stay under Lua local variable limits.

## Why

UE4SS generated type files can contain too many active top-level `local` declarations in one chunk. This tool splits files into `*.partNN.lua` chunks based on a configurable local declaration threshold.

## Install

No install step is required.

Run directly with Python from this folder:

```powershell
python .\lua_file_splitter.py --help
```

## Commands

### Split one file

```powershell
python .\lua_file_splitter.py single --source "D:\path\Engine.lua" --out-dir "D:\path\types_split" --max-locals 180
```

### Scan a directory recursively and build a full output tree

```powershell
python .\lua_file_splitter.py directory --root "D:\path\types" --out-root "D:\path\types_split" --max-locals 180
```

### Dry run

```powershell
python .\lua_file_splitter.py directory --root "D:\path\types" --out-root "D:\path\types_split" --max-locals 180 --dry-run
```

## Notes

- By default, files named like `*.partNN.lua` are skipped in directory mode.
- Relative folder structure from `--root` is preserved under `--out-root`.
- Header lines before the first `---@class` block are only included in part 1.
- In `directory` mode, files under the local threshold are copied to `--out-root` as-is.
- Files over the threshold are written as `*.partNN.lua` in `--out-root`.
- The original unsplit `.lua` file is not kept in `--out-root` for files that were split.
